"""Access granted on a provider's site: the address asked, the answer accepted once, the renewal."""

import json
import time
import unittest
import urllib.parse
import urllib.request

from kit.connections import Draft
from kit.contract import OAuth, ProviderError
from kit.dashboard import Dashboard, Install
from kit.oauth import AccessLost, Client, refreshed
from tests.support import KitTest

OAUTH = OAuth("https://accounts.example.org/auth", "https://accounts.example.org/token", "read")
CLIENT = Client("id", "secret")


def form(request: urllib.request.Request) -> dict[str, str]:
    """The fields sent to the token address."""
    assert isinstance(request.data, bytes)
    return dict(urllib.parse.parse_qsl(request.data.decode()))


class GoogleAuthorisation(KitTest):
    """The whole path, from the button to the first appointments."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 9000))
        draft = Draft("calendar-google", settings={"client_id": "my-id", "client_secret": "my-secret"})
        self.ident = self.dashboard.save(draft)

    def answer(self, request: urllib.request.Request) -> str:
        if request.full_url.startswith("https://oauth2.googleapis.com/token"):
            self.sent = form(request)
            return json.dumps({"access_token": "abc", "refresh_token": "def", "expires_in": 3600})
        self.assertEqual(request.get_header("Authorization"), "Bearer abc")
        if "calendarList" in request.full_url:
            return json.dumps({"items": [{"id": "me@x", "summary": "Perso", "selected": True}]})
        start = {"dateTime": "2099-01-01T10:00:00+01:00"}
        return json.dumps({"items": [{"summary": "Test", "start": start, "end": start}]})

    def test_nothing_is_read_before_the_authorisation(self) -> None:
        self.assertFalse(self.dashboard.state()["connections"][0]["authorised"])
        self.assertEqual(self.dashboard.state()["data"], {})

    def test_the_access_is_granted_once(self) -> None:
        self.web(self.answer)
        asked = urllib.parse.urlsplit(self.dashboard.authorise(self.ident))
        query = dict(urllib.parse.parse_qsl(asked.query))
        self.assertEqual(asked.netloc, "accounts.google.com")
        self.assertEqual(query["redirect_uri"], "http://127.0.0.1:9000/oauth/callback")
        self.assertEqual((query["access_type"], query["code_challenge_method"]), ("offline", "S256"))
        back = f"{query['redirect_uri']}?state={query['state']}&code=xyz"
        self.assertEqual(self.dashboard.finish_authorisation(back), self.ident)
        self.assertEqual((self.sent["code"], self.sent["client_secret"]), ("xyz", "my-secret"))
        self.assertEqual(self.dashboard.state()["data"]["calendar"]["events"][0]["title"], "Test")
        with self.assertRaisesRegex(ProviderError, "plus valable"):
            self.dashboard.finish_authorisation(back)

    def test_a_forged_or_refused_answer_changes_nothing(self) -> None:
        with self.assertRaises(ProviderError):
            self.dashboard.finish_authorisation("http://127.0.0.1:9000/oauth/callback?state=guess&code=x")
        query = urllib.parse.urlsplit(self.dashboard.authorise(self.ident)).query
        state = dict(urllib.parse.parse_qsl(query))["state"]
        with self.assertRaisesRegex(ProviderError, "pas été accordé"):
            self.dashboard.finish_authorisation(f"/oauth/callback?state={state}&error=access_denied")
        self.assertFalse(self.dashboard.state()["connections"][0]["authorised"])


class LostAccess(KitTest):
    """An application without a secret, whose access ends one day: Spotify's lasts six months."""

    def test_the_person_is_asked_to_authorise_again(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 9000))
        ident = dashboard.save(Draft("music-spotify", settings={"client_id": "my-id"}))
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(dashboard.authorise(ident)).query))["state"]
        token = {"access_token": "abc", "refresh_token": "def", "expires_in": 1}
        fake = self.web(lambda request: json.dumps(token) if "api/token" in request.full_url else (500, ""))
        dashboard.finish_authorisation(f"/oauth/callback?state={state}&code=xyz")
        self.assertNotIn("client_secret", form(fake.requests[0]))
        self.assertTrue(dashboard.state()["connections"][0]["authorised"])
        self.web(lambda _: (400, '{"error": "invalid_grant"}'))
        with self.assertRaisesRegex(ProviderError, "autorise-le à nouveau"):
            dashboard.run(ident)
        self.assertFalse(dashboard.state()["connections"][0]["authorised"])


class Renewal(KitTest):
    """The access that expires every hour."""

    def test_a_valid_access_is_not_asked_again(self) -> None:
        token = {"access_token": "a", "refresh_token": "r", "expires_at": time.time() + 100}
        self.assertIs(refreshed(OAUTH, CLIENT, token), token)

    def test_an_expired_one_is_renewed_and_keeps_its_key(self) -> None:
        fake = self.web(lambda _: json.dumps({"access_token": "new", "expires_in": 3600}))
        found = refreshed(OAUTH, CLIENT, {"access_token": "a", "refresh_token": "r", "expires_at": 0})
        self.assertEqual((found["access_token"], found["refresh_token"]), ("new", "r"))
        self.assertEqual(form(fake.requests[0])["grant_type"], "refresh_token")

    def test_a_withdrawn_access_says_what_to_do(self) -> None:
        self.web(lambda _: (400, '{"error": "invalid_grant"}'))
        with self.assertRaisesRegex(AccessLost, "autorise-le à nouveau"):
            refreshed(OAUTH, CLIENT, {"refresh_token": "r"})


if __name__ == "__main__":
    unittest.main()

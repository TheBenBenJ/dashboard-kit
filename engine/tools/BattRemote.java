import android.bluetooth.*;
import java.util.UUID;
import java.util.concurrent.*;

// Niveau de la télécommande du Chromecast et des autres accessoires connectés : Android TV ne le montre nulle part, mais ils ont le service Bluetooth standard (180F).
// En lecture seule. Compilé en dex par collecte-batteries.py, poussé dans /data/local/tmp, lancé par adb : CLASSPATH=… app_process /system/bin BattRemote
// Écrit une ligne par accessoire : « niveau<tab>N<tab>nom », « sans_niveau<tab>nom » ou « non_connecte<tab>nom ».
public class BattRemote {
    static final UUID SERVICE = UUID.fromString("0000180f-0000-1000-8000-00805f9b34fb");
    static final UUID NIVEAU = UUID.fromString("00002a19-0000-1000-8000-00805f9b34fb");

    static Object appel(BluetoothDevice d, String methode) throws Exception {
        return BluetoothDevice.class.getMethod(methode).invoke(d);
    }

    static int lireGatt(BluetoothDevice d) throws Exception {
        final int[] niveau = {-1};
        final CountDownLatch fin = new CountDownLatch(1);
        BluetoothGatt g = d.connectGatt(null, false, new BluetoothGattCallback() {
            @Override public void onConnectionStateChange(BluetoothGatt g, int statut, int etat) {
                if (etat == BluetoothProfile.STATE_CONNECTED) g.discoverServices();
                else fin.countDown();
            }
            @Override public void onServicesDiscovered(BluetoothGatt g, int statut) {
                BluetoothGattService s = g.getService(SERVICE);
                BluetoothGattCharacteristic c = s == null ? null : s.getCharacteristic(NIVEAU);
                if (c == null || !g.readCharacteristic(c)) fin.countDown();
            }
            @Override public void onCharacteristicRead(BluetoothGatt g, BluetoothGattCharacteristic c, byte[] v, int statut) {
                if (statut == BluetoothGatt.GATT_SUCCESS && v != null && v.length > 0) niveau[0] = v[0] & 0xff;
                fin.countDown();
            }
        }, BluetoothDevice.TRANSPORT_LE);
        fin.await(10, TimeUnit.SECONDS);
        if (g != null) { g.disconnect(); g.close(); }
        return niveau[0];
    }

    public static void main(String[] a) throws Exception {
        android.os.Looper.prepareMainLooper();
        Class.forName("android.app.ActivityThread").getMethod("initializeMainlineModules").invoke(null);  // hors d'une vraie appli, le Bluetooth n'est pas initialisé
        for (BluetoothDevice d : BluetoothAdapter.getDefaultAdapter().getBondedDevices()) {
            String nom = d.getName();
            if (!(Boolean) appel(d, "isConnected")) { System.out.println("non_connecte\t" + nom); continue; }
            int n = (Integer) appel(d, "getBatteryLevel");
            if (n < 0 && d.getType() != BluetoothDevice.DEVICE_TYPE_CLASSIC) n = lireGatt(d);
            System.out.println(n >= 0 && n <= 100 ? "niveau\t" + n + "\t" + nom : "sans_niveau\t" + nom);
        }
        System.exit(0);
    }
}

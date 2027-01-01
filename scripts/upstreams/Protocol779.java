import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.zip.InflaterInputStream;

/** Loopback integration test for a disposable offline-mode Minecraft 26.4.1 instance. */
public final class Protocol779 {
    private final DataInputStream input;
    private final DataOutputStream output;
    private boolean compression;

    private Protocol779(Socket socket) throws IOException {
        socket.setSoTimeout(30000);
        input = new DataInputStream(socket.getInputStream());
        output = new DataOutputStream(socket.getOutputStream());
    }

    private static int readVarInt(DataInputStream in) throws IOException {
        int value = 0;
        for (int shift = 0; shift < 35; shift += 7) {
            int next = in.readUnsignedByte();
            value |= (next & 127) << shift;
            if (next < 128) return value;
        }
        throw new IOException("Invalid VarInt");
    }

    private static void writeVarInt(DataOutputStream out, int value) throws IOException {
        while ((value & ~127) != 0) {
            out.writeByte(value & 127 | 128);
            value >>>= 7;
        }
        out.writeByte(value);
    }

    private static void string(DataOutputStream out, String value) throws IOException {
        byte[] bytes = value.getBytes(StandardCharsets.UTF_8);
        writeVarInt(out, bytes.length);
        out.write(bytes);
    }

    private interface Payload { void write(DataOutputStream out) throws IOException; }

    private void send(int type, Payload payload) throws IOException {
        var buf = new ByteArrayOutputStream();
        var out = new DataOutputStream(buf);
        // All responses are smaller than the default compression threshold.
        if (compression) out.writeByte(0);
        writeVarInt(out, type);
        payload.write(out);
        writeVarInt(output, buf.size());
        buf.writeTo(output);
        output.flush();
    }

    private DataInputStream receive() throws IOException {
        int size = readVarInt(input);
        if (size < 1 || size > 2097151) throw new IOException("Bad frame size");
        byte[] contents = new byte[size];
        input.readFully(contents);
        var frame = new DataInputStream(new ByteArrayInputStream(contents));
        if (!compression) return frame;
        int rawLength = readVarInt(frame);
        if (rawLength == 0) return frame;
        if (rawLength < 0 || rawLength > 8388608) throw new IOException("Bad compression length");
        try (var in = new InflaterInputStream(frame)) {
            byte[] raw = in.readNBytes(rawLength);
            if (raw.length != rawLength) throw new EOFException();
            return new DataInputStream(new ByteArrayInputStream(raw));
        }
    }

    private void exercise(int port) throws IOException {
        send(0, out -> {
            writeVarInt(out, 779);
            string(out, "127.0.0.1");
            out.writeShort(port);
            writeVarInt(out, 2);
        });
        send(0, out -> {
            string(out, "LeafProbe");
            UUID id = UUID.nameUUIDFromBytes("OfflinePlayer:LeafProbe".getBytes(StandardCharsets.UTF_8));
            out.writeLong(id.getMostSignificantBits());
            out.writeLong(id.getLeastSignificantBits());
        });
        boolean compressed = false;
        while (true) {
            var packet = receive();
            int type = readVarInt(packet);
            if (type == 2) break;
            if (type != 3 || readVarInt(packet) != 256) throw new IOException("Unexpected login packet " + type);
            compressed = true;
        }
        send(3, out -> {});
        compression = compressed;
        boolean configured = false;
        while (!configured) {
            var packet = receive();
            switch (readVarInt(packet)) {
                case 2 -> throw new IOException("Disconnected during configuration");
                case 3 -> { send(3, out -> {}); configured = true; }
                case 4 -> send(4, out -> out.writeLong(packet.readLong()));
                case 5 -> send(5, out -> out.writeInt(packet.readInt()));
                case 15 -> send(7, out -> writeVarInt(out, 0));
            }
        }
        boolean joined = false;
        int chunks = 0, entities = 0, teleports = 0, forgotten = 0;
        long end = System.nanoTime() + 60_000_000_000L;
        while (System.nanoTime() < end) {
            var packet = receive();
            switch (readVarInt(packet)) {
                case 1 -> entities++;
                case 12 -> send(11, out -> out.writeFloat(5.0f));
                case 33 -> throw new IOException("Disconnected during play");
                case 39 -> forgotten++;
                case 46 -> send(28, out -> out.writeLong(packet.readLong()));
                case 47 -> {
                    if (++chunks == 1) {
                        send(44, out -> {});
                        System.out.println("First chunk received");
                    }
                }
                case 51 -> joined = true;
                case 74 -> {
                    send(0, out -> {
                        writeVarInt(out, readVarInt(packet));
                        for (int axis = 0; axis < 3; axis++) out.writeDouble(packet.readDouble());
                        packet.skipNBytes(24);
                        out.writeFloat(packet.readFloat());
                        out.writeFloat(packet.readFloat());
                    });
                    teleports++;
                }
            }
            if (joined && chunks >= 9 && entities > 0 && teleports > 1 && forgotten > 0) {
                System.out.printf("PASS protocol=779 chunks=%d entities=%d teleports=%d forgotten=%d compression=%b%n",
                    chunks, entities, teleports, forgotten, compression);
                return;
            }
        }
        throw new IOException("Missing play packets, joined=" + joined + " chunks=" + chunks
            + " entities=" + entities + " teleports=" + teleports + " forgotten=" + forgotten);
    }

    public static void main(String[] args) throws IOException {
        int port = Integer.parseInt(args[0]);
        try (var socket = new Socket("127.0.0.1", port)) {
            new Protocol779(socket).exercise(port);
        }
    }
}

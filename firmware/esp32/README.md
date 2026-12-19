# AgriSmart ESP32 Firmware

This is the production-ready ESP32 firmware for the AgriSmart sensor node. It reads data from 5 sensors and sends it to the Node.js backend.

## Hardware Components & Wiring

| Component | ESP32 Pin | Protocol | Notes |
| :--- | :--- | :--- | :--- |
| **Capacitive Soil Moisture v2.0** | `GPIO34` (ADC1) | Analog | Requires calibration. |
| **DS18B20 Waterproof Temp** | `GPIO4` | OneWire | Requires a 4.7kΩ pull-up resistor between VCC and Data pin. |
| **DHT22 (AM2302) Temp/Humid** | `GPIO5` | Digital | |
| **BH1750 Light Intensity** | `GPIO21` (SDA)<br>`GPIO22` (SCL) | I2C | Connect to ESP32 standard I2C pins. |
| **YL-83 Rain Sensor** | `GPIO35` (ADC1) | Analog | Read from the analog output (A0) of the YL-83 comparator board. |

*Note: We strictly use ADC1 pins (`34`, `35`) for analog reading because ADC2 pins cannot be used while the ESP32 Wi-Fi is active.*

## Arduino IDE Setup

1. **Board Manager:** Install `esp32` by Espressif Systems. Select **DOIT ESP32 DEVKIT V1** or **ESP32 Dev Module**.
2. **Required Libraries:** Install these via **Sketch > Include Library > Manage Libraries**:
   - `ArduinoJson` (by Benoit Blanchon)
   - `OneWire` (by Paul Stoffregen)
   - `DallasTemperature` (by Miles Burton)
   - `DHT sensor library` (by Adafruit)
   - `Adafruit Unified Sensor` (Required by DHT library)
   - `BH1750` (by Christopher Laws)

## Configuration

Open `esp32.ino` and modify the following configuration constants at the top of the file:

```cpp
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Use your deployed Render URL in production (e.g., https://smartagri-backend.onrender.com/api/ingest/sensor)
// For local development, use your PC's local IP (e.g., http://192.168.1.100:5000/api/ingest/sensor)
const char* BACKEND_URL = "YOUR_BACKEND_URL/api/ingest/sensor";

// Ensure this matches the device ID you registered on the Dashboard
const char* DEVICE_ID = "ESP32-001"; 

// If you set DEVICE_SECRET in the backend .env, place it here.
const char* DEVICE_SECRET = "";
```

## Calibration

Analog sensors differ based on voltage and wear. You must calibrate the raw ADC values for your specific sensors in `esp32.ino`:

```cpp
const int SOIL_DRY = 4095; // ADC value when completely dry
const int SOIL_WET = 1500; // ADC value when submerged in water

const int RAIN_DRY = 4095; // ADC value when sensor is completely dry
const int RAIN_WET = 1000; // ADC value under heavy rain
```
*To calibrate, upload the code, dip the sensor in water/dry dirt, observe the "Raw" values printed in the Serial Monitor, and update these constants.*

## Expected JSON Payload

The firmware matches the backend API contract (`sensorPayloadSchema`) precisely:

```json
{
  "deviceId": "ESP32-001",
  "soilMoisture": 45,
  "soilMoistureRaw": 2850,
  "soilTemperature": 22.5,
  "airTemperature": 24.1,
  "humidity": 60.5,
  "lightIntensity": 320.4,
  "rainDetected": false,
  "rainRaw": 4095,
  "rainIntensity": 0
}
```

## Troubleshooting

- **Wi-Fi won't connect:** Ensure you are connecting to a 2.4GHz network (ESP32 does not support 5GHz).
- **`Error reading DS18B20`:** Verify the 4.7kΩ pull-up resistor is installed correctly.
- **HTTP Error -1 (Connection Refused):** If using a local IP, ensure your laptop's firewall allows incoming connections on port 5000, and both devices are on the exact same Wi-Fi network.
- **HTTP 403 Forbidden:** The `DEVICE_ID` is registered to a different user account on the backend. Delete it from the DB or use a different ID.
- **HTTP 401 Unauthorized:** The backend requires a `DEVICE_SECRET` but you didn't provide one in the firmware.

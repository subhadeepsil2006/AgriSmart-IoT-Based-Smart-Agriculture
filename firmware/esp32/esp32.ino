#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

// Sensor Libraries
#include <OneWire.h>
#include <DallasTemperature.h>
#include "DHT.h"
#include <Wire.h>
#include <BH1750.h>

// ==========================================
// CONFIGURATION
// ==========================================

// Wi-Fi Credentials
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Backend Configuration
// Replace with your Render backend URL (or local IP for testing)
const char* BACKEND_URL = "https://smartagri-backend.onrender.com/api/ingest/sensor";
// Change this to the Device ID you registered in the dashboard
const char* DEVICE_ID = "ESP32-001"; 
// Set this if backend uses DEVICE_SECRET. Otherwise leave empty.
const char* DEVICE_SECRET = ""; 

// Data transmission interval (milliseconds) - Default: 60 seconds
const unsigned long SEND_INTERVAL = 60000;

// ==========================================
// GPIO PIN MAPPINGS
// ==========================================

#define SOIL_MOISTURE_PIN 34 // Analog ADC1_CH6
#define ONE_WIRE_BUS      4  // DS18B20
#define DHT_PIN           5  // DHT22
#define RAIN_SENSOR_PIN   35 // Analog ADC1_CH7

#define DHT_TYPE          DHT22

// ==========================================
// SENSOR INSTANCES
// ==========================================

OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature ds18b20(&oneWire);
DHT dht(DHT_PIN, DHT_TYPE);
BH1750 lightMeter;

// ==========================================
// CALIBRATION VALUES
// ==========================================

// Capacitive Soil Moisture Sensor (Calibrate these values!)
// Air = ~4095, Water = ~1500 (Depends on voltage and ESP32 ADC)
const int SOIL_DRY = 4095;
const int SOIL_WET = 1500;

// YL-83 Rain Sensor
// Dry = 4095, Heavy Rain = ~1000
const int RAIN_DRY = 4095;
const int RAIN_WET = 1000;

unsigned long lastSendTime = 0;

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n--- AgriSmart ESP32 Sensor Node ---");

  // Initialize Wi-Fi
  connectToWiFi();

  // Initialize Sensors
  Serial.println("Initializing sensors...");
  
  // 1. DS18B20
  ds18b20.begin();
  
  // 2. DHT22
  dht.begin();
  
  // 3. BH1750 (I2C - Default SDA=21, SCL=22)
  Wire.begin();
  if (lightMeter.begin()) {
    Serial.println("BH1750 initialized.");
  } else {
    Serial.println("Error initializing BH1750");
  }

  // ADC resolution (ESP32 is 12-bit by default: 0-4095)
  analogReadResolution(12);

  Serial.println("Setup complete.");
}

void loop() {
  // Ensure Wi-Fi stays connected
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi dropped. Reconnecting...");
    connectToWiFi();
  }

  // Check if it's time to send data
  if (millis() - lastSendTime >= SEND_INTERVAL) {
    lastSendTime = millis();
    readSensorsAndSendData();
  }
}

void connectToWiFi() {
  Serial.print("Connecting to Wi-Fi: ");
  Serial.println(WIFI_SSID);
  
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWi-Fi connected!");
    Serial.print("IP Address: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nFailed to connect to Wi-Fi. Will retry later.");
  }
}

void readSensorsAndSendData() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Cannot send data: No Wi-Fi connection.");
    return;
  }

  Serial.println("\n--- Reading Sensors ---");

  // 1. Soil Moisture
  int soilRaw = analogRead(SOIL_MOISTURE_PIN);
  int soilMoisturePercent = map(soilRaw, SOIL_DRY, SOIL_WET, 0, 100);
  soilMoisturePercent = constrain(soilMoisturePercent, 0, 100);
  
  // 2. DS18B20 (Soil Temperature)
  ds18b20.requestTemperatures();
  float soilTemp = ds18b20.getTempCByIndex(0);
  if (soilTemp == DEVICE_DISCONNECTED_C) {
    soilTemp = 0.0; // Fallback or handle error
    Serial.println("Error reading DS18B20");
  }

  // 3. DHT22 (Air Temperature & Humidity)
  float humidity = dht.readHumidity();
  float airTemp = dht.readTemperature();
  if (isnan(humidity) || isnan(airTemp)) {
    Serial.println("Error reading DHT22");
    humidity = 0.0;
    airTemp = 0.0;
  }

  // 4. BH1750 (Light Intensity)
  float lightLux = lightMeter.readLightLevel();
  if (lightLux < 0) {
    lightLux = 0.0;
  }

  // 5. YL-83 (Rain Sensor)
  int rainRaw = analogRead(RAIN_SENSOR_PIN);
  int rainIntensity = map(rainRaw, RAIN_DRY, RAIN_WET, 0, 100);
  rainIntensity = constrain(rainIntensity, 0, 100);
  bool rainDetected = (rainIntensity > 15); // Threshold for detection

  // Print to Serial for debugging
  Serial.printf("Soil Moisture: %d%% (Raw: %d)\n", soilMoisturePercent, soilRaw);
  Serial.printf("Soil Temp: %.2f *C\n", soilTemp);
  Serial.printf("Air Temp: %.2f *C, Humidity: %.2f%%\n", airTemp, humidity);
  Serial.printf("Light: %.2f lx\n", lightLux);
  Serial.printf("Rain: %d%% (Raw: %d, Detected: %s)\n", rainIntensity, rainRaw, rainDetected ? "YES" : "NO");

  // Create JSON Payload
  // Use a reasonable buffer size for this payload
  StaticJsonDocument<512> doc;
  
  doc["deviceId"] = DEVICE_ID;
  doc["soilMoisture"] = soilMoisturePercent;
  doc["soilMoistureRaw"] = soilRaw;
  doc["soilTemperature"] = soilTemp;
  doc["airTemperature"] = airTemp;
  doc["humidity"] = humidity;
  doc["lightIntensity"] = lightLux;
  doc["rainDetected"] = rainDetected;
  doc["rainRaw"] = rainRaw;
  doc["rainIntensity"] = rainIntensity;

  String jsonPayload;
  serializeJson(doc, jsonPayload);
  
  Serial.println("Payload ready:");
  Serial.println(jsonPayload);

  // Send HTTP POST
  sendHttpPost(jsonPayload);
}

void sendHttpPost(const String& payload) {
  HTTPClient http;
  
  Serial.print("Sending POST to: ");
  Serial.println(BACKEND_URL);
  
  http.begin(BACKEND_URL);
  http.addHeader("Content-Type", "application/json");
  
  if (strlen(DEVICE_SECRET) > 0) {
    http.addHeader("X-Device-Key", DEVICE_SECRET);
  }
  
  // Set timeout to 10 seconds
  http.setTimeout(10000);

  int httpResponseCode = http.POST(payload);

  if (httpResponseCode > 0) {
    Serial.printf("HTTP Response code: %d\n", httpResponseCode);
    String response = http.getString();
    Serial.println("Backend response:");
    Serial.println(response);
  } else {
    Serial.printf("HTTP POST Error code: %d\n", httpResponseCode);
    Serial.println(http.errorToString(httpResponseCode));
  }

  http.end();
}

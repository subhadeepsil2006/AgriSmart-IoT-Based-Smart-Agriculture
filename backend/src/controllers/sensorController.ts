import { Request, Response } from 'express';
import SensorReading from '../models/SensorReading';

/**
 * GET /api/sensor/dashboard
 *
 * Returns the latest sensor reading for a given deviceId.
 */
export const getDashboardData = async (
  req: Request,
  res: Response
): Promise<void> => {
  try {
    const userId = (req as any).user?.id || (req as any).user?._id;
    let deviceId =

      (req.query.deviceId as string) ||
      process.env.DEFAULT_DEVICE_ID ||
      'ESP32-001';

    // SECURITY: Ensure user owns this device or claim it if new
    const Device = require('../models/Device').default;
    let device = await Device.findOne({ deviceId });
    if (!device) {
      device = await Device.create({ deviceId, ownerId: userId, name: 'My ESP32 DevKit' });
    } else if (device.ownerId.toString() !== userId.toString()) {
      res.status(403).json({ message: 'Access denied: Device belongs to another user' });
      return;
    }

    const latest = await SensorReading
      .findOne({ deviceId })
      .sort({ timestamp: -1 })
      .lean();

    if (!latest) {
      res.json({
        hasData: false,
        deviceId,
        message:
          'No sensor data received yet. Waiting for ESP32 to send readings.',
        data: null,
      });
      return;
    }

    res.json({
      hasData: true,
      deviceId: latest.deviceId,

      // Soil moisture
      soilMoisture: latest.soilMoisture,
      soilMoistureRaw: latest.soilMoistureRaw,

      // Temperature
      soilTemperature: latest.soilTemperature,
      airTemperature: latest.airTemperature,

      // Humidity
      humidity: latest.humidity,

      // Light
      lightIntensity: latest.lightIntensity,

      // Rain
      rainDetected: latest.rainDetected,
      rainRaw: latest.rainRaw,
      rainIntensity: latest.rainIntensity,

      // Timestamp
      timestamp: latest.timestamp,
    });
  } catch (error) {
    console.error('getDashboardData error:', error);

    res.status(500).json({
      message: 'Server error',
      error,
    });
  }
};

/**
 * GET /api/sensor/history
 *
 * Returns the last N sensor readings for a deviceId.
 * Used by the History page.
 */
export const getSensorHistory = async (
  req: Request,
  res: Response
): Promise<void> => {
  try {
    const userId = (req as any).user?.id || (req as any).user?._id;
    let deviceId =
      (req.query.deviceId as string) ||
      process.env.DEFAULT_DEVICE_ID ||
      'ESP32-001';

    // SECURITY: Ensure user owns this device
    const Device = require('../models/Device').default;
    let device = await Device.findOne({ deviceId });
    if (!device) {
      device = await Device.create({ deviceId, ownerId: userId, name: 'My ESP32 DevKit' });
    } else if (device.ownerId.toString() !== userId.toString()) {
      res.status(403).json({ message: 'Access denied: Device belongs to another user' });
      return;
    }

    const limit = Math.min(
      parseInt(req.query.limit as string) || 50,
      500
    );

    const readings = await SensorReading
      .find({ deviceId })
      .sort({ timestamp: -1 })
      .limit(limit)
      .lean();

    res.json({
      deviceId,
      count: readings.length,
      readings: readings.reverse(),
    });
  } catch (error) {
    console.error('getSensorHistory error:', error);

    res.status(500).json({
      message: 'Server error',
      error,
    });
  }
};
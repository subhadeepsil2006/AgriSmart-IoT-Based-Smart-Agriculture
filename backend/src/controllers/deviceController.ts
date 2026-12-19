import { Request, Response } from 'express';
import DeviceModel from '../models/Device';
import { z } from 'zod';

const updateIpSchema = z.object({
  ipAddress: z.string().min(7).max(15), // Basic IPv4 length validation
});

/**
 * GET /api/device/:deviceId
 * Get device details including IP address.
 */
export const getDeviceDetails = async (req: Request, res: Response): Promise<void> => {
  try {
    const userId = (req as any).user?.id || (req as any).user?._id;
    const { deviceId } = req.params;
    const device = await (DeviceModel as any).findOne({ deviceId }).lean();

    if (!device) {
      res.status(404).json({ message: 'Device not found' });
      return;
    }

    if (device.ownerId.toString() !== userId.toString()) {
      res.status(403).json({ message: 'Access denied: Device belongs to another user' });
      return;
    }

    res.json({
      deviceId: device.deviceId,
      name: device.name,
      location: device.location,
      ipAddress: device.ipAddress,
      isOnline: device.isOnline,
      lastSeen: device.lastSeen,
    });
  } catch (error) {
    console.error('getDeviceDetails error:', error);
    res.status(500).json({ message: 'Server error', error });
  }
};

/**
 * PATCH /api/device/:deviceId/ip
 * Update the ESP32 IP address.
 */
export const updateDeviceIp = async (req: Request, res: Response): Promise<void> => {
  try {
    const userId = (req as any).user?.id || (req as any).user?._id;
    const { deviceId } = req.params;

    const parsed = updateIpSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ message: 'Invalid payload', errors: parsed.error.flatten() });
      return;
    }

    const { ipAddress } = parsed.data;

    let device = await (DeviceModel as any).findOne({ deviceId });
    if (!device) {
      res.status(404).json({ message: 'Device not found in the database. Please register the device first.' });
      return;
    }

    if (device.ownerId.toString() !== userId.toString()) {
      res.status(403).json({ message: 'Access denied: Device belongs to another user' });
      return;
    }

    device.ipAddress = ipAddress;
    await device.save();

    res.json({
      message: 'Device IP address updated successfully',
      ipAddress: device.ipAddress,
    });
  } catch (error) {
    console.error('updateDeviceIp error:', error);
    res.status(500).json({ message: 'Server error', error });
  }
};

import { Router } from 'express';
import { getDeviceDetails, updateDeviceIp } from '../controllers/deviceController';
import { authMiddleware } from '../middleware/authMiddleware';

const router = Router();

// GET /api/device/:deviceId
router.get('/:deviceId', authMiddleware, getDeviceDetails);

// PATCH /api/device/:deviceId/ip
router.patch('/:deviceId/ip', authMiddleware, updateDeviceIp);

export default router;

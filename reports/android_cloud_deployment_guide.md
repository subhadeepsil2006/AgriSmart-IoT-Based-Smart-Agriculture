# SmartAgri Android Cloud Deployment Guide

This guide walks you through deploying your permanent HTTPS backend and AI services on Render, and linking your Android application to them without relying on localhost or ngrok.

## Step 1: Deploy the AI Service (Deploy First)
The AI service must be deployed first so we can provide its URL to the backend.

1. Go to your **Render Dashboard** (https://dashboard.render.com).
2. Click **New +** and select **Web Service**.
3. Select **Build and deploy from a Git repository** and connect your SmartAgri GitHub repository.
4. Configure the service:
   - **Name:** `smartagri-ai`
   - **Root Directory:** `ai-service`
   - **Runtime:** `Docker`
   - **Region:** `Singapore` (or closest region)
   - **Branch:** `master`
   - **Instance Type:** **Standard** (Requires at least 2GB RAM to load TensorFlow into memory. Do not use Starter/Free).
5. Click **Advanced**:
   - **Add Environment Variable:**
     - Key: `PORT` | Value: `8000`
   - **Health Check Path:** `/health`
6. Click **Create Web Service**. 
7. *Wait until the deployment completes.* 
8. Once live, **copy the AI service URL** (e.g., `https://smartagri-ai.onrender.com`).

---

## Step 2: Deploy the Node.js Backend
Next, deploy the backend service that your Android app and ESP32 will communicate with.

1. In the Render Dashboard, click **New +** and select **Web Service**.
2. Connect your SmartAgri GitHub repository.
3. Configure the service:
   - **Name:** `smartagri-backend`
   - **Root Directory:** `backend`
   - **Runtime:** `Node`
   - **Build Command:** `npm install && npm run build`
   - **Start Command:** `node dist/index.js`
   - **Instance Type:** **Starter** (or Free for testing)
4. Click **Advanced**:
   - **Health Check Path:** `/api/health`
5. **Add Environment Variables:**

| Key | Value | Secret? | Where to obtain |
| :--- | :--- | :---: | :--- |
| `NODE_ENV` | `production` | No | - |
| `PORT` | `10000` | No | - |
| `AI_SERVICE_URL` | *(Paste URL from Step 1)* | No | Render (AI Service Dashboard) |
| `MONGODB_URI` | *(Your MongoDB URI)* | **YES** | MongoDB Atlas Dashboard |
| `JWT_SECRET` | *(Your secret string)* | **YES** | You created this locally |
| `CLOUDINARY_CLOUD_NAME` | *(Your cloud name)* | No | Cloudinary Dashboard |
| `CLOUDINARY_API_KEY` | *(Your API key)* | **YES** | Cloudinary Dashboard |
| `CLOUDINARY_API_SECRET` | *(Your API secret)* | **YES** | Cloudinary Dashboard |
| `CORS_ORIGINS` | `capacitor://localhost,http://localhost` | No | - |
| `DEVICE_SECRET` | *(Your ESP32 secret)* | **YES** | (Optional) Your ESP32 config |

> [!IMPORTANT]
> **Firebase Configuration**: If you are using Firebase Admin, you must upload your `serviceAccountKey.json` as a **Secret File** in the Render Dashboard under **Environment -> Secret Files**. Set the filename to `/opt/render/project/src/backend/serviceAccountKey.json` and set `FIREBASE_SERVICE_ACCOUNT_PATH` to `./serviceAccountKey.json`.

6. Click **Create Web Service**.
7. *Wait until the deployment completes.*
8. Once live, **copy the Backend service URL** (e.g., `https://smartagri-backend.onrender.com`).

---

## Step 3: Configure and Rebuild the Android App

Now that the backend is permanently hosted, we must instruct the Android application to point to it.

1. Open `frontend/.env.production` on your computer.
2. Update the API URL to your new Render Backend URL:
   ```env
   VITE_API_BASE_URL=https://smartagri-backend.onrender.com
   ```
3. Open your terminal in the `frontend` directory and rebuild the React app:
   ```bash
   npm run build
   ```
4. Sync the new production build into the Android Capacitor project:
   ```bash
   npx cap sync
   ```
5. Open Android Studio to build the final APK:
   ```bash
   npx cap open android
   ```
6. In Android Studio, select **Build > Build Bundle(s) / APK(s) > Build APK(s)**.
7. Install the newly generated APK onto your Android device.

---

## Step 4: Final End-to-End Testing

To verify the production deployment:

1. **Test the Backend:** Open `https://smartagri-backend.onrender.com/api/health` in a browser. It should return status `UP`.
2. **Test the Android App:** 
   - Disconnect your Android device from your computer/Wi-Fi (use Mobile Data) to guarantee it's not using a local network.
   - Open the SmartAgri app.
   - Log in or fetch telemetry data.
   - Run a **Plant Disease Prediction** using the camera or gallery.
3. **Verify ESP32 (Optional):** If your ESP32 is running, ensure its code is updated to POST to `https://smartagri-backend.onrender.com/api/sensor/data` instead of the old ngrok URL.

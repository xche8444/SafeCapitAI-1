# SafeCapitAI Mobile

Expo app for the SafeCapitAI backend.

## Prerequisites


- [Node.js](https://nodejs.org/) 18+ (includes npm)
- [Expo Go](https://expo.dev/go) on your phone, or Xcode / Android Studio for simulators


## Setup

1. Start the backend from the repo root:

```powershell
docker compose up -d
```

2. Create `mobile/.env`:

```env
EXPO_PUBLIC_API_BASE_URL=http://YOUR_MACHINE_IP:8000
```

Use your LAN IP for a physical phone. For emulators: Android `http://10.0.2.2:8000`, iOS `http://localhost:8000`.

3. Install and run:

```powershell
cd mobile
npm install
npx expo start
```

Scan the QR code with Expo Go, or press `i` / `a` for a simulator.

If you change `.env`, restart with `npx expo start -c`.

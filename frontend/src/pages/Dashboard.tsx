import React from 'react';
import { motion } from 'framer-motion';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import api from '@/api/axios';
import {
  Droplets, Thermometer, ThermometerSun,
  Wind, CloudRain, Sun, Leaf, AlertTriangle,
  Loader2, Wifi, WifiOff, RefreshCw, Camera, BarChart3, Sprout, ArrowRight
} from 'lucide-react';
import { SensorCard } from '@/components/SensorCard';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { useSocketSensor } from '@/hooks/useSocketSensor';
import { useCropHistory } from '@/hooks/useCropAnalysis';
import { cn } from '@/utils';

const container = {
  hidden: { opacity: 0 },
  show: { opacity: 1, transition: { staggerChildren: 0.06 } },
};

const Dashboard: React.FC = () => {
  const navigate = useNavigate();
  const { sensorData: liveData, status: socketStatus, lastUpdated } = useSocketSensor();
  const { data: cropHistory } = useCropHistory();

  const { data: fetchedData, isLoading, isError, refetch } = useQuery({
    queryKey: ['dashboardData'],
    queryFn: async () => {
      const response = await api.get('/sensor/dashboard', { params: { deviceId: 'ESP32-001' } });
      return response.data;
    },
    refetchInterval: liveData ? false : 20000,
    staleTime: 10000,
  });

  const sensorPayload = liveData || (fetchedData?.hasData ? fetchedData : null);
  const noDataYet = !liveData && (!fetchedData || !fetchedData.hasData);
  const latestScan = cropHistory?.records?.[0];

  if (isLoading && !liveData) {
    return (
      <div className="flex h-[80vh] items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  if (isError && !liveData) {
    return (
      <div className="flex h-[80vh] flex-col items-center justify-center space-y-4">
        <AlertTriangle className="h-12 w-12 text-destructive" />
        <h2 className="text-xl font-semibold">Failed to load sensor data</h2>
        <Button onClick={() => refetch()} variant="outline">
          <RefreshCw className="mr-2 h-4 w-4" /> Try Again
        </Button>
      </div>
    );
  }

  const soilRaw = sensorPayload?.soilMoistureRaw ?? 0;

  return (
    <div className="space-y-6 pb-8">
      {/* ── Hero Banner ── */}
      <div className="rounded-2xl border border-primary/15 bg-gradient-to-br from-primary/12 via-card to-card p-5 sm:p-6 shadow-xs">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant="outline"
                className={cn(
                  'gap-1.5 px-2.5 py-0.5 text-xs font-medium',
                  socketStatus === 'connected'
                    ? 'border-emerald-500/40 text-emerald-700 dark:text-emerald-400 bg-emerald-500/10'
                    : socketStatus === 'connecting'
                    ? 'border-amber-500/40 text-amber-600 bg-amber-500/10'
                    : 'border-destructive/40 text-destructive bg-destructive/10'
                )}
              >
                {socketStatus === 'connected' ? (
                  <><Wifi className="h-3 w-3" /> ESP32 Live</>
                ) : socketStatus === 'connecting' ? (
                  <><Loader2 className="h-3 w-3 animate-spin" /> Connecting</>
                ) : (
                  <><WifiOff className="h-3 w-3" /> Offline</>
                )}
              </Badge>
              <Badge variant="secondary" className="text-xs">
                Leaf &amp; Produce AI Ready
              </Badge>
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
              Farm Overview
            </h1>
            <p className="text-sm text-muted-foreground">
              Real-time ESP32 field telemetry, crop leaf diagnostics, and produce condition screening.
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <Button onClick={() => navigate('/crop-health')} className="gap-2 shadow-xs">
              <Camera className="h-4 w-4" />
              Scan Leaf or Produce
            </Button>
            <Button onClick={() => navigate('/history')} variant="outline" className="gap-2">
              <BarChart3 className="h-4 w-4" />
              Analytics
            </Button>
          </div>
        </div>
      </div>

      {/* ── No data yet ── */}
      {noDataYet && (
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
          <Card className="border-amber-500/20 bg-amber-50/40 dark:bg-amber-950/10">
            <CardContent className="flex items-start gap-4 pt-6">
              <AlertTriangle className="h-6 w-6 text-amber-500 shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold text-amber-700 dark:text-amber-400">
                  Waiting for ESP32 sensor data
                </p>
                <p className="text-sm text-amber-600/80 dark:text-amber-500/80 mt-1">
                  No readings have been received yet. Make sure your ESP32 DevKit is powered on and
                  sending data to <code className="bg-muted px-1 rounded text-xs">POST /api/ingest/sensor</code>.
                </p>
              </div>
            </CardContent>
          </Card>
        </motion.div>
      )}

      {/* ── Sensor Cards (Soil Moisture Raw ADC only) ── */}
      {sensorPayload && (
        <>
          <motion.div
            variants={container}
            initial="hidden"
            animate="show"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
          >
            <SensorCard
              title="Soil Moisture (Raw)"
              value={soilRaw}
              unit="ADC"
              icon={Droplets}
              status={soilRaw > 3000 ? 'warning' : 'normal'}
              lastUpdated={lastUpdated ? lastUpdated.toLocaleTimeString() : 'Just now'}
            />
            <SensorCard
              title="Soil Temperature"
              value={sensorPayload.soilTemperature}
              unit="°C"
              icon={Thermometer}
              status={sensorPayload.soilTemperature > 35 ? 'warning' : 'normal'}
              lastUpdated={lastUpdated ? lastUpdated.toLocaleTimeString() : 'Just now'}
            />
            <SensorCard
              title="Air Temperature"
              value={sensorPayload.airTemperature}
              unit="°C"
              icon={ThermometerSun}
              status={sensorPayload.airTemperature > 38 ? 'warning' : 'normal'}
              lastUpdated={lastUpdated ? lastUpdated.toLocaleTimeString() : 'Just now'}
            />
            <SensorCard
              title="Humidity"
              value={sensorPayload.humidity}
              unit="%"
              icon={Wind}
              status={
                sensorPayload.humidity < 30 ? 'warning' :
                sensorPayload.humidity > 90 ? 'warning' : 'normal'
              }
              lastUpdated={lastUpdated ? lastUpdated.toLocaleTimeString() : 'Just now'}
            />
            <SensorCard
              title="Light Intensity"
              value={sensorPayload.lightIntensity.toLocaleString()}
              unit="lux"
              icon={Sun}
              status="normal"
              lastUpdated={lastUpdated ? lastUpdated.toLocaleTimeString() : 'Just now'}
            />
            <SensorCard
              title="Rain Status"
              value={sensorPayload.rainDetected ? 'Raining' : 'Dry'}
              icon={CloudRain}
              status={sensorPayload.rainDetected ? 'warning' : 'normal'}
              lastUpdated={lastUpdated ? lastUpdated.toLocaleTimeString() : 'Just now'}
            />
            <SensorCard
              title="Rain (Raw)"
              value={sensorPayload.rainRaw ?? 0}
              unit="ADC"
              icon={CloudRain}
              status="normal"
              lastUpdated={lastUpdated ? lastUpdated.toLocaleTimeString() : 'Just now'}
            />
            <SensorCard
              title="Rain Intensity"
              value={sensorPayload.rainIntensity ?? 0}
              unit="%"
              icon={CloudRain}
              status={sensorPayload.rainIntensity > 50 ? 'warning' : 'normal'}
              lastUpdated={lastUpdated ? lastUpdated.toLocaleTimeString() : 'Just now'}
            />
          </motion.div>

          {/* ── Bottom summary cards ── */}
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-12">
            <motion.div
              className="lg:col-span-5"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.15 }}
            >
              <Card className="h-full border-border/70">
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">Environmental Summary</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="flex items-center justify-between gap-4">
                    <div className="flex items-center space-x-3">
                      <div className="p-2.5 rounded-xl bg-amber-500/10">
                        <Sun className="h-8 w-8 text-amber-500" />
                      </div>
                      <div>
                        <div className="text-2xl sm:text-3xl font-bold">{sensorPayload.airTemperature}°C</div>
                        <div className="text-xs text-muted-foreground">
                          {sensorPayload.rainDetected ? 'Rain Detected' : 'Clear Conditions'}
                        </div>
                      </div>
                    </div>
                    <div className="text-right space-y-1">
                      <div className="text-xs">
                        Humidity: <span className="font-semibold">{sensorPayload.humidity}%</span>
                      </div>
                      <div className="text-xs">
                        Light: <span className="font-semibold">{sensorPayload.lightIntensity.toLocaleString()} lux</span>
                      </div>
                      <div className="text-xs">
                        Soil (Raw): <span className="font-semibold">{soilRaw} ADC</span>
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </motion.div>

            <motion.div
              className="lg:col-span-4"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.2 }}
            >
              <Card className="h-full bg-primary/5 border-primary/20">
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center text-base text-primary">
                    <Leaf className="mr-2 h-4.5 w-4.5" />
                    Smart Suggestion
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-sm leading-relaxed">
                    {soilRaw > 3000
                      ? `Soil moisture (raw) is at ${soilRaw} ADC (dry range). Consider irrigation to maintain optimal crop health.`
                      : sensorPayload.airTemperature > 36
                      ? `Air temperature is high at ${sensorPayload.airTemperature}°C. Ensure adequate plant ventilation.`
                      : sensorPayload.rainDetected
                      ? 'Rain detected. Natural irrigation in progress — monitor soil moisture levels.'
                      : `All sensors are within normal range. Soil moisture (raw): ${soilRaw} ADC. Continue regular monitoring.`
                    }
                  </p>
                </CardContent>
              </Card>
            </motion.div>

            <motion.div
              className="lg:col-span-3"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.25 }}
            >
              <Card className="h-full border-border/70">
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center text-base">
                    <Sprout className="mr-2 h-4.5 w-4.5 text-primary" />
                    Crop AI Status
                  </CardTitle>
                  <CardDescription className="text-xs">
                    {cropHistory?.count ?? 0} recorded scans
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {latestScan ? (
                    <div className="text-xs space-y-0.5">
                      <p className="text-muted-foreground">Latest scan:</p>
                      <p className="font-semibold text-foreground truncate">
                        {latestScan.analysis?.crop
                          ? `${latestScan.analysis.crop} — ${latestScan.analysis.disease}`
                          : latestScan.analysis?.disease || 'Pending analysis'}
                      </p>
                    </div>
                  ) : (
                    <p className="text-xs text-muted-foreground">
                      Scan plant leaves (14 crops) or fruits &amp; vegetables (Healthy vs Rotten).
                    </p>
                  )}
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full justify-between text-xs"
                    onClick={() => navigate('/crop-health')}
                  >
                    Open Crop Scanner <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </CardContent>
              </Card>
            </motion.div>
          </div>
        </>
      )}
    </div>
  );
};

export default Dashboard;

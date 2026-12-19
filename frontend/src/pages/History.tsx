import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import api from '@/api/axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Button } from '@/components/ui/button';
import { AlertTriangle, RefreshCw, Loader2, BarChart2 } from 'lucide-react';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
  BarChart, Bar, AreaChart, Area
} from 'recharts';

// ── Types ─────────────────────────────────────────────────────────────────────
interface SensorReading {
  timestamp: string;
  soilMoisture: number;
  soilMoistureRaw: number;
  soilTemperature: number;
  airTemperature: number;
  humidity: number;
  lightIntensity: number;
  rainDetected: boolean;
  rainRaw: number;
  rainIntensity: number;
}

interface ChartPoint {
  time: string;
  soilMoisture: number;
  soilMoistureRaw: number;
  soilTemperature: number;
  airTemperature: number;
  humidity: number;
  lightIntensity: number;
  rainRaw: number;
  rainIntensity: number;
}

// ── Helpers ───────────────────────────────────────────────────────────────────
function toChartPoint(r: SensorReading): ChartPoint {
  const d = new Date(r.timestamp);
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return {
    time,
    soilMoisture: r.soilMoisture,
    soilMoistureRaw: r.soilMoistureRaw,
    soilTemperature: r.soilTemperature,
    airTemperature: r.airTemperature,
    humidity: r.humidity,
    lightIntensity: r.lightIntensity,
    rainRaw: r.rainRaw,
    rainIntensity: r.rainIntensity,
  };
}

// ── Shared chart styles ───────────────────────────────────────────────────────
const gridStyle = { strokeDasharray: '3 3', stroke: 'hsl(var(--border))', vertical: false as false };
const axisStyle = { stroke: 'hsl(var(--muted-foreground))', fontSize: 11, tickLine: false as false, axisLine: false as false };
const tooltipStyle = {
  contentStyle: { borderRadius: '8px', border: '1px solid hsl(var(--border))', backgroundColor: 'hsl(var(--card))' },
};

// ── Empty / Error states ──────────────────────────────────────────────────────
const EmptyState: React.FC = () => (
  <div className="flex flex-col items-center justify-center py-20 gap-4 text-center">
    <BarChart2 className="h-14 w-14 text-muted-foreground/40" />
    <div>
      <p className="font-semibold text-foreground">No historical data yet</p>
      <p className="text-sm text-muted-foreground mt-1">
        Data will appear here once your ESP32 sends readings to the backend.
      </p>
    </div>
  </div>
);

// ── Main component ────────────────────────────────────────────────────────────
const History: React.FC = () => {
  const [limit, setLimit] = useState<50 | 100 | 200>(50);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['sensorHistory', limit],
    queryFn: async () => {
      const res = await api.get('/sensor/history', { params: { limit } });
      return res.data as { deviceId: string; count: number; readings: SensorReading[] };
    },
    staleTime: 30000,
    refetchInterval: 60000, // auto-refresh every 60s
  });

  const chartData: ChartPoint[] = (data?.readings ?? []).map(toChartPoint);
  const hasData = chartData.length > 0;

  const tabContent = (
    <div className="space-y-6">
      {!hasData ? (
        <EmptyState />
      ) : (
        <div className="grid gap-6 md:grid-cols-2">

          {/* Air Humidity */}
          <Card className="shadow-sm">
            <CardHeader>
              <CardTitle>Air Humidity</CardTitle>
              <CardDescription>Relative air humidity (%)</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                    <CartesianGrid {...gridStyle} />
                    <XAxis dataKey="time" {...axisStyle} />
                    <YAxis {...axisStyle} tickFormatter={(v) => `${v}%`} domain={[0, 100]} />
                    <Tooltip {...tooltipStyle} />
                    <Legend />
                    <Line type="monotone" dataKey="humidity" name="Air Humidity (%)" stroke="#0ea5e9" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Temperature */}
          <Card className="shadow-sm">
            <CardHeader>
              <CardTitle>Temperature Trends</CardTitle>
              <CardDescription>Air temperature (°C) vs soil temperature (°C)</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                    <CartesianGrid {...gridStyle} />
                    <XAxis dataKey="time" {...axisStyle} />
                    <YAxis {...axisStyle} tickFormatter={(v) => `${v}°C`} />
                    <Tooltip {...tooltipStyle} />
                    <Legend />
                    <Line type="monotone" dataKey="airTemperature" name="Air Temp (°C)" stroke="#f59e0b" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                    <Line type="monotone" dataKey="soilTemperature" name="Soil Temp (°C)" stroke="#f97316" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Light Intensity */}
          <Card className="shadow-sm">
            <CardHeader>
              <CardTitle>Light Intensity</CardTitle>
              <CardDescription>Sunlight exposure in lux (BH1750)</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                    <CartesianGrid {...gridStyle} />
                    <XAxis dataKey="time" {...axisStyle} />
                    <YAxis {...axisStyle} tickFormatter={(v) => `${v}`} />
                    <Tooltip cursor={{ fill: 'hsl(var(--muted))' }} {...tooltipStyle} />
                    <Bar dataKey="lightIntensity" name="Light (lux)" fill="#eab308" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Soil Moisture Raw ADC */}
          <Card className="shadow-sm">
            <CardHeader>
              <CardTitle>Soil Moisture Raw ADC</CardTitle>
              <CardDescription>Raw ADC value (4095 = Dry, 0 = Wet)</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                    <defs>
                      <linearGradient id="gradSoilRaw" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="hsl(var(--primary))" stopOpacity={0.25} />
                        <stop offset="95%" stopColor="hsl(var(--primary))" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid {...gridStyle} />
                    <XAxis dataKey="time" {...axisStyle} />
                    <YAxis {...axisStyle} domain={[0, 4095]} />
                    <Tooltip {...tooltipStyle} formatter={(v: any) => [`${v} ADC`, 'Soil Raw']} />
                    <Area type="monotone" dataKey="soilMoistureRaw" name="Soil Raw (ADC)" stroke="hsl(var(--primary))" strokeWidth={2} fillOpacity={1} fill="url(#gradSoilRaw)" dot={false} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Rain Intensity % */}
          <Card className="shadow-sm">
            <CardHeader>
              <CardTitle>Rain Intensity</CardTitle>
              <CardDescription>Rain intensity percentage (YL-83)</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                    <defs>
                      <linearGradient id="gradRain" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#6366f1" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid {...gridStyle} />
                    <XAxis dataKey="time" {...axisStyle} />
                    <YAxis {...axisStyle} tickFormatter={(v) => `${v}%`} domain={[0, 100]} />
                    <Tooltip {...tooltipStyle} />
                    <Area type="monotone" dataKey="rainIntensity" name="Rain Intensity (%)" stroke="#6366f1" strokeWidth={2} fillOpacity={1} fill="url(#gradRain)" dot={false} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Rain Raw ADC */}
          <Card className="shadow-sm">
            <CardHeader>
              <CardTitle>Rain Raw ADC</CardTitle>
              <CardDescription>Raw ADC value from rain sensor (4095 = Dry, lower = Wetter)</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                    <CartesianGrid {...gridStyle} />
                    <XAxis dataKey="time" {...axisStyle} />
                    <YAxis {...axisStyle} domain={[0, 4095]} tickFormatter={(v) => `${v}`} />
                    <Tooltip {...tooltipStyle} formatter={(v: any) => [`${v} ADC`, 'Rain Raw']} />
                    <Line type="monotone" dataKey="rainRaw" name="Rain Raw (ADC)" stroke="#818cf8" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

        </div>
      )}
    </div>
  );

  return (
    <div className="space-y-6 pb-8">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Analytics & History</h1>
          <p className="text-muted-foreground">
            Historical trends from MongoDB — last{' '}
            <span className="font-medium">{data?.count ?? 0}</span> readings from{' '}
            <span className="font-medium">{data?.deviceId ?? 'ESP32-001'}</span>.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-sm text-muted-foreground">Show:</span>
          {([50, 100, 200] as const).map((n) => (
            <Button
              key={n}
              size="sm"
              variant={limit === n ? 'default' : 'outline'}
              onClick={() => setLimit(n)}
            >
              {n}
            </Button>
          ))}
          <Button size="sm" variant="ghost" onClick={() => refetch()}>
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {isLoading && (
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      )}

      {isError && !isLoading && (
        <div className="flex flex-col items-center justify-center py-16 gap-4">
          <AlertTriangle className="h-10 w-10 text-destructive" />
          <p className="font-semibold">Failed to load sensor history</p>
          <Button variant="outline" onClick={() => refetch()}>
            <RefreshCw className="mr-2 h-4 w-4" /> Retry
          </Button>
        </div>
      )}

      {!isLoading && !isError && (
        <Tabs defaultValue="all" className="w-full">
          <TabsList className="bg-muted mb-4">
            <TabsTrigger value="all">Overview</TabsTrigger>
            <TabsTrigger value="moisture">Moisture</TabsTrigger>
            <TabsTrigger value="temperature">Temperature</TabsTrigger>
            <TabsTrigger value="rain">Rain</TabsTrigger>
          </TabsList>

          {/* All charts */}
          <TabsContent value="all">{tabContent}</TabsContent>

          {/* Moisture-focused tab */}
          <TabsContent value="moisture">
            {!hasData ? <EmptyState /> : (
              <div className="grid gap-6">
                <Card className="shadow-sm">
                  <CardHeader><CardTitle>Soil Moisture Raw ADC</CardTitle><CardDescription>ADC value (4095 = Dry, 0 = Wet)</CardDescription></CardHeader>
                  <CardContent>
                    <div className="h-[300px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                          <CartesianGrid {...gridStyle} />
                          <XAxis dataKey="time" {...axisStyle} />
                          <YAxis {...axisStyle} domain={[0, 4095]} />
                          <Tooltip {...tooltipStyle} formatter={(v: any) => [`${v} ADC`, 'Soil Raw']} />
                          <Line type="monotone" dataKey="soilMoistureRaw" name="Soil Raw (ADC)" stroke="#3b82f6" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
              </div>
            )}
          </TabsContent>

          {/* Temperature-focused tab */}
          <TabsContent value="temperature">
            {!hasData ? <EmptyState /> : (
              <Card className="shadow-sm">
                <CardHeader><CardTitle>Temperature History</CardTitle><CardDescription>Air and soil temperatures (°C)</CardDescription></CardHeader>
                <CardContent>
                  <div className="h-[350px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                        <CartesianGrid {...gridStyle} />
                        <XAxis dataKey="time" {...axisStyle} />
                        <YAxis {...axisStyle} tickFormatter={(v) => `${v}°C`} />
                        <Tooltip {...tooltipStyle} />
                        <Legend />
                        <Line type="monotone" dataKey="airTemperature" name="Air Temp (°C)" stroke="#f59e0b" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                        <Line type="monotone" dataKey="soilTemperature" name="Soil Temp (°C)" stroke="#f97316" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                        <Line type="monotone" dataKey="humidity" name="Humidity (%)" stroke="#0ea5e9" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>
            )}
          </TabsContent>

          {/* Rain-focused tab */}
          <TabsContent value="rain">
            {!hasData ? <EmptyState /> : (
              <div className="grid gap-6 md:grid-cols-2">
                <Card className="shadow-sm">
                  <CardHeader><CardTitle>Rain Intensity %</CardTitle><CardDescription>0% = Dry, 100% = Heavy rain</CardDescription></CardHeader>
                  <CardContent>
                    <div className="h-[300px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                          <defs>
                            <linearGradient id="gradRain2" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="#6366f1" stopOpacity={0.3} />
                              <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid {...gridStyle} />
                          <XAxis dataKey="time" {...axisStyle} />
                          <YAxis {...axisStyle} tickFormatter={(v) => `${v}%`} domain={[0, 100]} />
                          <Tooltip {...tooltipStyle} />
                          <Area type="monotone" dataKey="rainIntensity" name="Rain Intensity (%)" stroke="#6366f1" strokeWidth={2} fillOpacity={1} fill="url(#gradRain2)" dot={false} />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
                <Card className="shadow-sm">
                  <CardHeader><CardTitle>Rain Raw ADC</CardTitle><CardDescription>Raw ADC from YL-83 (4095 = Dry)</CardDescription></CardHeader>
                  <CardContent>
                    <div className="h-[300px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
                          <CartesianGrid {...gridStyle} />
                          <XAxis dataKey="time" {...axisStyle} />
                          <YAxis {...axisStyle} domain={[0, 4095]} />
                          <Tooltip {...tooltipStyle} formatter={(v: any) => [`${v} ADC`, 'Rain Raw']} />
                          <Line type="monotone" dataKey="rainRaw" name="Rain Raw (ADC)" stroke="#818cf8" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
              </div>
            )}
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
};

export default History;
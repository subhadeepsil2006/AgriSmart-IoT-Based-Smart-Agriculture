import React, { useEffect, useState } from 'react';
import { Bell, UserCircle, Menu, Sun, Moon } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useLocation, useNavigate } from 'react-router-dom';
import { useNotificationContext } from '@/context/NotificationContext';

interface HeaderProps {
  onMenuClick?: () => void;
}

const ROUTE_TITLES: Record<string, string> = {
  '/': 'Dashboard',
  '/sensor-data': 'Sensor Monitoring',
  '/crop-health': 'Crop & Produce Scanner',
  '/plant-disease': 'Leaf & Produce AI',
  '/weather': 'Weather Forecast',
  '/history': 'Analytics & History',
  '/notifications': 'Notifications',
  '/device': 'ESP32 Device',
  '/profile': 'Profile',
  '/settings': 'Settings',
};

export const Header: React.FC<HeaderProps> = ({ onMenuClick }) => {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { unreadCount } = useNotificationContext();
  const [isDark, setIsDark] = useState(false);

  useEffect(() => {
    setIsDark(document.documentElement.classList.contains('dark'));
  }, []);

  const toggleTheme = () => {
    const next = !isDark;
    setIsDark(next);
    document.documentElement.classList.toggle('dark', next);
    try {
      localStorage.setItem('agrismart_theme', next ? 'dark' : 'light');
    } catch {
      // ignore
    }
  };

  const title = ROUTE_TITLES[pathname] ?? 'AgriSmart';

  return (
    <header className="flex h-16 items-center justify-between border-b bg-card/85 backdrop-blur-md px-4 md:px-6 shadow-xs">
      <div className="flex items-center gap-3">
        <Button
          variant="ghost"
          size="icon"
          className="md:hidden"
          onClick={onMenuClick}
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5 text-muted-foreground" />
        </Button>
        <div>
          <h2 className="text-base sm:text-lg font-semibold text-foreground leading-tight">{title}</h2>
          <p className="text-[11px] text-muted-foreground hidden sm:block">
            Multi-Crop AI Diagnostics &amp; Live Farm Telemetry
          </p>
        </div>
      </div>
      <div className="flex items-center gap-1.5 md:gap-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleTheme}
          aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
        >
          {isDark ? (
            <Sun className="h-4.5 w-4.5 text-amber-400" />
          ) : (
            <Moon className="h-4.5 w-4.5 text-muted-foreground" />
          )}
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="relative"
          id="header-notifications-btn"
          onClick={() => navigate('/notifications')}
          aria-label={`Notifications${unreadCount > 0 ? ` (${unreadCount} unread)` : ''}`}
        >
          <Bell className="h-5 w-5 text-muted-foreground" />
          {unreadCount > 0 && (
            <span
              className="absolute top-1 right-1 flex h-4 w-4 items-center justify-center rounded-full bg-destructive text-[9px] font-bold text-destructive-foreground"
              aria-hidden="true"
            >
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          )}
        </Button>
        <Button variant="ghost" size="icon" onClick={() => navigate('/profile')} aria-label="Profile">
          <UserCircle className="h-6 w-6 text-muted-foreground" />
        </Button>
      </div>
    </header>
  );
};

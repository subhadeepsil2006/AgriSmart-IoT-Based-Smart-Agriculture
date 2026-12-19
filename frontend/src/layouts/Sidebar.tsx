import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard, Activity, Cloud, Bell, User,
  History, Leaf, Cpu, Settings, Camera, Sparkles
} from 'lucide-react';
import { cn } from '@/utils';

const sections = [
  {
    label: 'Farm Monitoring',
    items: [
      { name: 'Dashboard', href: '/', icon: LayoutDashboard },
      { name: 'Sensors', href: '/sensor-data', icon: Activity },
      { name: 'Weather', href: '/weather', icon: Cloud },
      { name: 'History', href: '/history', icon: History },
    ],
  },
  {
    label: 'Multi-Crop AI',
    items: [
      { name: 'Crop Health', href: '/crop-health', icon: Leaf },
      { name: 'Plant Disease AI', href: '/plant-disease', icon: Camera },
    ],
  },
  {
    label: 'System',
    items: [
      { name: 'Notifications', href: '/notifications', icon: Bell },
      { name: 'Device', href: '/device', icon: Cpu },
      { name: 'Profile', href: '/profile', icon: User },
      { name: 'Settings', href: '/settings', icon: Settings },
    ],
  },
];

interface SidebarProps {
  onLinkClick?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ onLinkClick }) => {
  return (
    <div className="flex h-full w-64 flex-col bg-card border-r shadow-sm">
      <div className="flex h-16 items-center gap-2.5 px-4 border-b bg-gradient-to-r from-primary/10 via-transparent to-transparent">
        <div className="w-9 h-9 rounded-xl bg-primary text-primary-foreground flex items-center justify-center shadow-sm">
          <Leaf className="h-5 w-5" />
        </div>
        <div>
          <span className="text-lg font-bold tracking-tight text-foreground block leading-none">
            AgriSmart
          </span>
          <span className="text-[10px] font-medium text-primary flex items-center gap-1 mt-0.5">
            <Sparkles className="h-2.5 w-2.5" /> 14-Crop AI Platform
          </span>
        </div>
      </div>

      <nav className="flex-1 space-y-5 px-3 py-4 overflow-y-auto">
        {sections.map((section) => (
          <div key={section.label} className="space-y-1">
            <p className="px-3 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/80">
              {section.label}
            </p>
            {section.items.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.name}
                  to={item.href}
                  end={item.href === '/'}
                  onClick={onLinkClick}
                  className={({ isActive }) =>
                    cn(
                      'group flex items-center px-3 py-2 text-sm font-medium rounded-lg transition-all',
                      isActive
                        ? 'bg-primary text-primary-foreground shadow-xs'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                    )
                  }
                >
                  <Icon className="mr-3 h-4.5 w-4.5 flex-shrink-0" aria-hidden="true" />
                  {item.name}
                </NavLink>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="p-3 border-t">
        <div className="rounded-xl bg-primary/5 border border-primary/15 p-3 text-xs">
          <p className="font-semibold text-foreground">Dual-Mode Plant &amp; Produce AI</p>
          <p className="text-muted-foreground mt-0.5 text-[11px]">
            Leaf disease (38 classes) + Fruit &amp; Veg (Healthy vs Rotten) scanners.
          </p>
        </div>
      </div>
    </div>
  );
};

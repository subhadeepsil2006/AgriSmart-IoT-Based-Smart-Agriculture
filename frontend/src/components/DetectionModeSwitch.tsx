import React from 'react';
import { Leaf, Apple } from 'lucide-react';
import { cn } from '@/utils';
import type { DetectionMode } from '@/services/plantDiseaseApi';

interface DetectionModeSwitchProps {
  mode: DetectionMode;
  onChange: (mode: DetectionMode) => void;
  disabled?: boolean;
}

export const DetectionModeSwitch: React.FC<DetectionModeSwitchProps> = ({
  mode,
  onChange,
  disabled = false,
}) => {
  return (
    <div
      className="grid grid-cols-2 gap-1.5 rounded-xl bg-muted/60 p-1.5 border border-border/60"
      role="tablist"
      aria-label="Detection mode selector"
    >
      <button
        type="button"
        role="tab"
        aria-selected={mode === 'leaf'}
        disabled={disabled}
        onClick={() => onChange('leaf')}
        className={cn(
          'flex items-center justify-center gap-2 rounded-lg px-3 py-2.5 text-xs sm:text-sm font-semibold transition-all cursor-pointer disabled:opacity-60',
          mode === 'leaf'
            ? 'bg-primary text-primary-foreground shadow-xs'
            : 'text-muted-foreground hover:text-foreground hover:bg-background/50'
        )}
      >
        <Leaf className="h-4 w-4 shrink-0" />
        <span>Leaf Disease Detection</span>
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={mode === 'produce'}
        disabled={disabled}
        onClick={() => onChange('produce')}
        className={cn(
          'flex items-center justify-center gap-2 rounded-lg px-3 py-2.5 text-xs sm:text-sm font-semibold transition-all cursor-pointer disabled:opacity-60',
          mode === 'produce'
            ? 'bg-primary text-primary-foreground shadow-xs'
            : 'text-muted-foreground hover:text-foreground hover:bg-background/50'
        )}
      >
        <Apple className="h-4 w-4 shrink-0" />
        <span>Fruit &amp; Vegetable Detection</span>
      </button>
    </div>
  );
};

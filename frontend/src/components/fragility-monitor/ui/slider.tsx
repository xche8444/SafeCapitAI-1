import * as React from 'react'

import { cn } from '../../../lib/utils'

type SliderProps = Omit<React.InputHTMLAttributes<HTMLInputElement>, 'defaultValue' | 'onChange' | 'type' | 'value'> & {
  defaultValue?: number[]
  onValueChange?: (value: number[]) => void
  value?: number[]
}

const Slider = React.forwardRef<HTMLInputElement, SliderProps>(
  ({ className, defaultValue, max = 100, min = 0, onValueChange, step = 1, value, ...props }, ref) => {
    const currentValue = value?.[0] ?? defaultValue?.[0] ?? Number(min)
    const minValue = Number(min)
    const maxValue = Number(max)
    const progress = maxValue > minValue ? ((currentValue - minValue) / (maxValue - minValue)) * 100 : 0

    return (
      <input
        ref={ref}
        type="range"
        min={min}
        max={max}
        step={step}
        value={currentValue}
        onChange={(event) => onValueChange?.([Number(event.target.value)])}
        className={cn(
          'h-2 w-full cursor-pointer appearance-none rounded-full border border-primary/20 bg-secondary accent-primary focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50',
          className,
        )}
        style={{
          background: `linear-gradient(to right, hsl(var(--primary)) ${Math.max(0, Math.min(100, progress))}%, hsl(var(--secondary)) ${Math.max(0, Math.min(100, progress))}%)`,
        }}
        {...props}
      />
    )
  },
)
Slider.displayName = 'Slider'

export { Slider }

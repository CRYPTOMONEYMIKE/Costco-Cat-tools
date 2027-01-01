import { useState } from "react";
import { parseNumber } from "../lib/format";

type FieldProps = {
  id: string;
  label: string;
  hint?: string;
  value: number;
  onChange: (value: number) => void;
  onBlur?: () => void;
  min?: number;
  max?: number;
  step?: number;
  slider?: boolean;
  log?: boolean;
  logMin?: number;
  snapZero?: boolean;
  suffix?: string;
};

const SNAP_STEPS = 200;

function toSlider(value: number, min: number, max: number, log: boolean): number {
  if (!log) return value;
  const safeMin = Math.max(min, 1e-12);
  const safeVal = Math.min(max, Math.max(safeMin, value || safeMin));
  return Math.log(safeVal);
}

function fromSlider(slider: number, log: boolean): number {
  return log ? Math.exp(slider) : slider;
}

function roundSliderValue(next: number, log: boolean, suffix?: string): number {
  if (!log) return Number(next.toFixed(2));
  if (next >= 1000) return Math.round(next);
  if (suffix === "USD" && next >= 1) return Number(next.toFixed(2));
  return Number(next.toPrecision(4));
}

function formatDisplay(value: number): string {
  if (!Number.isFinite(value)) return "0";
  if (Math.abs(value) >= 1000) {
    const rounded = Math.abs(value - Math.round(value)) < 1e-6 ? Math.round(value) : value;
    return rounded.toLocaleString("en-US", { maximumFractionDigits: 2 });
  }
  return String(value);
}

function snapValueToSlider(value: number, logMin: number, max: number): number {
  if (!(value > 0)) return 0;
  const lo = Math.max(logMin, 1e-12);
  const hi = Math.max(max, lo * 1.0001);
  const clamped = Math.min(hi, Math.max(lo, value));
  const t = (Math.log(clamped) - Math.log(lo)) / (Math.log(hi) - Math.log(lo));
  return 1 + t * (SNAP_STEPS - 1);
}

function snapSliderToValue(slider: number, logMin: number, max: number): number {
  if (slider <= 0) return 0;
  const lo = Math.max(logMin, 1e-12);
  const hi = Math.max(max, lo * 1.0001);
  const t = Math.min(1, Math.max(0, (slider - 1) / (SNAP_STEPS - 1)));
  return Math.exp(Math.log(lo) + t * (Math.log(hi) - Math.log(lo)));
}

export function Field({
  id,
  label,
  hint,
  value,
  onChange,
  onBlur,
  min = 0,
  max = 100,
  step,
  slider = false,
  log = false,
  logMin,
  snapZero = false,
  suffix,
}: FieldProps) {
  const [focused, setFocused] = useState(false);
  const [draft, setDraft] = useState("");
  const useSnap = Boolean(log && snapZero);
  const rangeMin = useSnap ? Math.max(logMin ?? 100, 1e-12) : min;
  const sliderMin = useSnap ? 0 : log ? Math.log(Math.max(min, 1e-12)) : min;
  const sliderMax = useSnap ? SNAP_STEPS : log ? Math.log(Math.max(max, min + 1e-12)) : max;
  const sliderValue = useSnap
    ? snapValueToSlider(value, rangeMin, max)
    : toSlider(value, min, max, log);

  return (
    <div className="field">
      <div className="field-head">
        <label htmlFor={id}>{label}</label>
        {hint ? <span className="hint">{hint}</span> : null}
      </div>
      <div className="field-row">
        <input
          id={id}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={focused ? draft : formatDisplay(value)}
          onFocus={() => {
            setFocused(true);
            setDraft(Number.isFinite(value) ? String(value) : "0");
          }}
          onBlur={() => {
            setFocused(false);
            onChange(parseNumber(draft));
            onBlur?.();
          }}
          onChange={(event) => {
            setDraft(event.target.value);
            onChange(parseNumber(event.target.value));
          }}
        />
        {suffix ? <span className="suffix">{suffix}</span> : null}
      </div>
      {slider ? (
        <input
          className="slider"
          type="range"
          min={sliderMin}
          max={sliderMax}
          step={step ?? (useSnap ? 1 : log ? (sliderMax - sliderMin) / 200 : (max - min) / 200 || 1)}
          value={Math.min(sliderMax, Math.max(sliderMin, sliderValue))}
          aria-label={`${label} slider`}
          onChange={(event) => {
            const raw = Number(event.target.value);
            const next = useSnap ? snapSliderToValue(raw, rangeMin, max) : fromSlider(raw, log);
            onChange(next === 0 ? 0 : roundSliderValue(next, log || useSnap, suffix));
          }}
        />
      ) : null}
    </div>
  );
}

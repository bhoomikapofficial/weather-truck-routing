import { useEffect, useId, useRef, useState } from "react";
import { suggestLocations } from "../api";

/**
 * Accessible autocomplete (ARIA combobox). `value` is {text, place}; `place`
 * is set once a suggestion is chosen so the backend can skip geocoding.
 */
export default function LocationInput({ label, value, onChange, error, placeholder }) {
  const id = useId();
  const [options, setOptions] = useState([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [busy, setBusy] = useState(false);
  const abortRef = useRef(null);

  useEffect(() => {
    const text = value.text.trim();
    if (value.place || text.length < 3) {
      setOptions([]);
      return undefined;
    }
    const timer = setTimeout(async () => {
      abortRef.current?.abort();
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      setBusy(true);
      try {
        const data = await suggestLocations(text, ctrl.signal);
        setOptions(data.results || []);
        setActive(-1);
      } catch (err) {
        if (err.name !== "AbortError") setOptions([]);
      } finally {
        if (abortRef.current === ctrl) setBusy(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [value.text, value.place]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const choose = (opt) => {
    onChange({ text: opt.label, place: opt });
    setOpen(false);
    setOptions([]);
  };

  const onKeyDown = (e) => {
    if (!open || !options.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => (a + 1) % options.length); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => (a <= 0 ? options.length - 1 : a - 1)); }
    else if (e.key === "Enter" && active >= 0) { e.preventDefault(); choose(options[active]); }
    else if (e.key === "Escape") setOpen(false);
  };

  const listId = `${id}-list`;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="combo">
        <input
          id={id}
          type="text"
          role="combobox"
          aria-expanded={open && options.length > 0}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={active >= 0 ? `${id}-opt-${active}` : undefined}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-err` : undefined}
          autoComplete="off"
          placeholder={placeholder}
          value={value.text}
          onChange={(e) => { onChange({ text: e.target.value, place: null }); setOpen(true); }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 120)}
          onKeyDown={onKeyDown}
        />
        {busy && <span className="combo-busy" aria-hidden="true" />}
        {open && options.length > 0 && (
          <ul id={listId} role="listbox" className="combo-list">
            {options.map((o, i) => (
              <li
                key={`${o.lat},${o.lng}`}
                id={`${id}-opt-${i}`}
                role="option"
                aria-selected={i === active}
                className={i === active ? "active" : ""}
                onMouseDown={(e) => { e.preventDefault(); choose(o); }}
              >
                {o.label}
              </li>
            ))}
          </ul>
        )}
      </div>
      {error && <p className="field-error" id={`${id}-err`}>{error}</p>}
    </div>
  );
}

import { useState } from "react";
import LocationInput from "./LocationInput";

const pad = (n) => String(n).padStart(2, "0");
const toDateStr = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const toTimeStr = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

function defaultDeparture() {
  const d = new Date(Date.now() + 3600_000);
  d.setMinutes(0, 0, 0);
  return d;
}

const INTERVALS = [10, 25, 50];

export default function TripForm({ onSubmit, loading, serverErrors }) {
  const start = defaultDeparture();
  const [origin, setOrigin] = useState({ text: "", place: null });
  const [destination, setDestination] = useState({ text: "", place: null });
  const [date, setDate] = useState(toDateStr(start));
  const [time, setTime] = useState(toTimeStr(start));
  const [load, setLoad] = useState("");
  const [interval, setInterval] = useState(25);
  const [clientErrors, setClientErrors] = useState({});

  const errors = { ...serverErrors, ...clientErrors };

  const toPayload = (o, d, dt, tm, ld, iv) => {
    const departure = new Date(`${dt}T${tm}`);
    const loc = (v) => (v.place ? { label: v.place.label, lat: v.place.lat, lng: v.place.lng } : v.text.trim());
    return {
      origin: loc(o),
      destination: loc(d),
      departure_datetime: departure.toISOString(),
      load_weight_lb: Number(ld),
      checkpoint_interval_miles: iv,
    };
  };

  const validate = () => {
    const e = {};
    if (origin.text.trim().length < 2) e.origin = "Enter where the trip starts.";
    if (destination.text.trim().length < 2) e.destination = "Enter where the trip ends.";
    if (origin.text.trim() && origin.text.trim().toLowerCase() === destination.text.trim().toLowerCase())
      e.destination = "Destination must be different from the origin.";
    if (!date) e.departure_date = "Choose a departure date.";
    if (!time) e.departure_time = "Choose a departure time.";
    if (date && time && Number.isNaN(new Date(`${date}T${time}`).getTime())) e.departure_date = "That date or time isn't valid.";
    if (!(Number(load) > 0)) e.load_weight_lb = "Enter the load weight in pounds (more than 0).";
    return e;
  };

  const submit = (ev) => {
    ev.preventDefault();
    const e = validate();
    setClientErrors(e);
    if (Object.keys(e).length === 0) onSubmit(toPayload(origin, destination, date, time, load, interval));
  };

  const useExample = () => {
    setOrigin({ text: "Dallas, TX", place: null });
    setDestination({ text: "Denver, CO", place: null });
    setLoad("42000");
    setClientErrors({});
  };

  const clearErr = (...keys) => setClientErrors((c) => Object.fromEntries(Object.entries(c).filter(([k]) => !keys.includes(k))));

  return (
    <form className="panel form" onSubmit={submit} noValidate>
      <div className="panel-head">
        <h2>Plan a trip</h2>
        <button type="button" className="link-btn" onClick={useExample}>Fill an example</button>
      </div>

      <LocationInput label="Origin" placeholder="City, address or place" value={origin}
        onChange={(v) => { setOrigin(v); clearErr("origin"); }} error={errors.origin} />
      <LocationInput label="Destination" placeholder="City, address or place" value={destination}
        onChange={(v) => { setDestination(v); clearErr("destination"); }} error={errors.destination} />

      <div className="row-2">
        <div className="field">
          <label htmlFor="dep-date">Departure date</label>
          <input id="dep-date" type="date" value={date} min={toDateStr(new Date())}
            aria-invalid={Boolean(errors.departure_date || errors.departure_datetime)}
            onChange={(e) => { setDate(e.target.value); clearErr("departure_date"); }} />
          {errors.departure_date && <p className="field-error">{errors.departure_date}</p>}
        </div>
        <div className="field">
          <label htmlFor="dep-time">Departure time</label>
          <input id="dep-time" type="time" value={time}
            aria-invalid={Boolean(errors.departure_time)}
            onChange={(e) => { setTime(e.target.value); clearErr("departure_time"); }} />
          {errors.departure_time && <p className="field-error">{errors.departure_time}</p>}
        </div>
      </div>
      {errors.departure_datetime && <p className="field-error">{errors.departure_datetime}</p>}

      <div className="field">
        <label htmlFor="load">Load weight (lb)</label>
        <input id="load" type="number" inputMode="numeric" min="1" step="100" placeholder="e.g. 42000" value={load}
          aria-invalid={Boolean(errors.load_weight_lb)}
          onChange={(e) => { setLoad(e.target.value); clearErr("load_weight_lb"); }} />
        {errors.load_weight_lb && <p className="field-error">{errors.load_weight_lb}</p>}
      </div>

      <fieldset className="field">
        <legend>Check the weather every</legend>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint interval in miles">
          {INTERVALS.map((v) => (
            <label key={v} className={interval === v ? "on" : ""}>
              <input type="radio" name="interval" value={v} checked={interval === v} onChange={() => setInterval(v)} />
              {v} miles
            </label>
          ))}
        </div>
        {errors.checkpoint_interval_miles && <p className="field-error">{errors.checkpoint_interval_miles}</p>}
      </fieldset>

      <button className="primary" type="submit" disabled={loading}>
        {loading ? "Analyzing routes" : "Find the safest route"}
      </button>
    </form>
  );
}

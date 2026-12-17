export default function Notice({ error, onRetry }) {
  const titles = {
    network_error: "Can't reach the server",
    location_not_found: "Location not found",
    no_routes_found: "No route found",
    routing_provider_error: "Routing service problem",
    weather_provider_error: "Weather service problem",
    validation_error: "Check the trip details",
  };
  return (
    <div className="notice" role="alert">
      <strong>{titles[error.code] || "Something went wrong"}</strong>
      <p>{error.message}</p>
      {error.retryable && onRetry && (
        <button type="button" className="secondary" onClick={onRetry}>Try again with the same trip</button>
      )}
    </div>
  );
}

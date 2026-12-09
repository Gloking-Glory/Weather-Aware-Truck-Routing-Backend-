# Weather-Aware Truck Routing Backend

A Django REST API that calculates alternative truck routes and evaluates weather-related driving risks along each route.

The application combines truck routing data from the TomTom Routing API with hourly weather forecasts from Open-Meteo. It evaluates weather conditions at checkpoints along each route, calculates risk across individual route segments, and recommends a route when the available data supports a complete assessment.

## Features

- Calculates alternative truck routes using TomTom.
- Generates route checkpoints using a configurable sampling interval.
- Retrieves hourly weather forecasts for route checkpoints.
- Evaluates wind, rainfall and snowfall risks, including adjustments based on cargo weight.
- Divides routes into identifiable risk segments with individual GeoJSON geometries.
- Calculates route-level risk summaries, including assessed, partially assessed and unavailable mileage.
- Compares alternative routes using the established risk-ranking rules.
- Identifies situations where no safe route can be recommended.
- Reports missing weather data explicitly instead of assuming conditions are safe.

## Technology

- Python
- Django 5.2
- Django REST Framework
- HTTPX
- TomTom Routing API
- Open-Meteo Forecast API
- Pytest
- pytest-django
- respx

## Project structure

```text
Weather-Aware-Truck-Routing-Backend/
├── route_analysis/
│   ├── api/
│   │   ├── response_mapping.py
│   │   ├── serializers.py
│   │   ├── urls.py
│   │   └── views.py
│   ├── clients/
│   │   ├── open_meteo.py
│   │   ├── tomtom.py
│   │   └── tomtom_normalizer.py
│   ├── domain/
│   │   ├── forecast.py
│   │   ├── risk.py
│   │   ├── route.py
│   │   ├── route_geometry.py
│   │   ├── route_recommendation.py
│   │   ├── route_risk.py
│   │   └── weather.py
│   └── services/
│       └── analysis.py
├── tests/
│   ├── api/
│   ├── clients/
│   ├── domain/
│   └── services/
├── weather_aware_truck_routing/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── .env.example
├── .gitignore
├── manage.py
├── pytest.ini
├── requirements.txt
└── README.md
```

## Architecture

The backend separates HTTP handling, external provider communication, domain logic and service orchestration.

### API layer

Validates incoming requests, handles HTTP responses and maps analysis results into the public JSON response.

### Provider clients

Communicate with TomTom and Open-Meteo. They handle HTTP requests, timeouts, provider response validation and provider-specific errors.

### Domain layer

Contains the core application logic for route geometry, checkpoint generation, weather normalization, forecast matching, risk classification, route risk aggregation and recommendations.

### Analysis service

Coordinates route calculation, checkpoint generation, weather retrieval, risk assessments and route comparison.

The route-analysis process is calculated per request. The application does not persist route analysis results.

## Requirements

- Python compatible with the installed Django 5.2 release.
- A TomTom API key.
- Internet access to communicate with TomTom and Open-Meteo.

The Open-Meteo forecast endpoint currently used by the application does not require an API key.

## Installation

Clone the repository:

```bash
git clone https://github.com/Gloking-Glory/Weather-Aware-Truck-Routing-Backend-.git
cd Weather-Aware-Truck-Routing-Backend-
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Create a local environment file.

### Windows PowerShell

```powershell
Copy-Item .env.example .env
```

Update `.env` with your configuration:

```env
SECRET_KEY=your_django_secret_key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

TOMTOM_API_KEY=your_tomtom_api_key

CORS_ALLOWED_ORIGINS=http://localhost:3000
```

### Environment variables

| Variable | Description |
| --- | --- |
| `SECRET_KEY` | Django secret key. |
| `DEBUG` | Enables or disables Django debug mode. |
| `ALLOWED_HOSTS` | Comma-separated list of permitted hostnames. |
| `TOMTOM_API_KEY` | API key used for TomTom route calculations. |
| `CORS_ALLOWED_ORIGINS` | Comma-separated list of frontend origins permitted by CORS. |

Keep `.env` out of version control. Use `.env.example` as the configuration template.

## Running the application

Start the development server:

```bash
python manage.py runserver
```

The API will be available at:

```text
http://127.0.0.1:8000
```

## API

All application API endpoints are under `/api/v1/`.

### Health check

**GET `/api/v1/health/`**

Checks whether the API is responding.

Example response:

```json
{
  "status": "healthy",
  "service": "weather-aware-truck-routing"
}
```

### Analyze a route

**POST `/api/v1/routes/analyze/`**

Calculates alternative truck routes and evaluates their weather-related risks.

#### Request body

```json
{
  "origin": {
    "name": "Lagos",
    "latitude": 6.5244,
    "longitude": 3.3792
  },
  "destination": {
    "name": "Ibadan",
    "latitude": 7.3775,
    "longitude": 3.947
  },
  "departure_time": "2026-12-10T08:00:00+01:00",
  "load_weight_lbs": 25000,
  "sampling_interval_miles": 25
}
```

The locations and departure time are illustrative. Supply valid coordinates and a departure time appropriate to the journey.

#### Request fields

| Field | Type | Requirements |
| --- | --- | --- |
| `origin` | Object | Requires `name`, `latitude` and `longitude`. |
| `destination` | Object | Requires `name`, `latitude` and `longitude`. |
| `departure_time` | ISO 8601 datetime | Must include timezone information, such as `Z` or `+01:00`. |
| `load_weight_lbs` | Integer | Must be at least 1. |
| `sampling_interval_miles` | Integer | Must be `10`, `25` or `50`. |

Additional validation:

- Latitude must be between -90 and 90.
- Longitude must be between -180 and 180.
- Location names cannot exceed 120 characters.
- Origin and destination must have different coordinates.
- Coordinates must be finite numbers.
- Unknown request fields are rejected.
- Departure time must be timezone-aware.

### Successful response

A successful route analysis returns HTTP `200`.

The top-level response contains:

| Field | Description |
| --- | --- |
| `analysis_status` | Overall route recommendation status. |
| `recommended_route_id` | ID of the recommended route, or `null` when no recommendation is available. |
| `weather_provider_status` | Overall status of the weather provider response. |
| `routes` | Alternative routes and their analysis data. |

Each route contains:

- `id` and `name`
- `distance_miles` and `duration_minutes`
- `geometry`: route geometry represented as a GeoJSON `LineString`
- `risk_summary_miles`: mileage grouped by risk level and assessment coverage
- `risk_segments`: identifiable route sections with distances, GeoJSON geometries and hourly risk forecasts
- `checkpoints`: route checkpoints with arrival estimates, weather data and forecast assessments

GeoJSON coordinates use the standard `[longitude, latitude]` order.

### Recommendation statuses

| Status | Meaning |
| --- | --- |
| `RECOMMENDED` | A fully assessed route meets the recommendation requirements. |
| `NO_SAFE_ROUTE` | Every available route has a known `NO_TRAVEL` hazard. |
| `INSUFFICIENT_DATA` | No route can be recommended using the available assessments. |

Routes with known `NO_TRAVEL` hazards are excluded from recommendation, including when the assessment is partial.

A route must have complete assessments for its segments and arrival checkpoint to be eligible for recommendation.

Eligible routes are ranked by:

1. Severe-risk mileage.
2. High-risk mileage.
3. Average risk score.
4. Journey duration.

### Risk levels

- `LOW`
- `MODERATE`
- `HIGH`
- `SEVERE`
- `NO_TRAVEL`

### Risk assessment statuses

| Status | Meaning |
| --- | --- |
| `COMPLETE` | All required weather factors are available for the assessment. |
| `PARTIAL` | Some weather factors are available, but others are missing. |
| `UNAVAILABLE` | No usable assessment is available. |

Partial assessments retain known risk information. However, they do not establish that the route is safe.

### Forecast availability

Each checkpoint includes:

- `forecast_status`
- `available_forecast_hours`
- `missing_forecast_hours`
- `weather`
- `forecasts`

The forecast covers the checkpoint's estimated arrival time and the following 48 hours, giving up to 49 hourly forecast samples.

| Status | Meaning |
| --- | --- |
| `COMPLETE` | All 49 expected hourly samples are available. |
| `PARTIAL` | At least one sample is available, but some expected samples are missing. |
| `UNAVAILABLE` | No expected hourly samples are available. |

Unavailable forecast hours are omitted from the `forecasts` array and identified in `missing_forecast_hours`.

The backend does not substitute later forecast samples for missing hours or assume that unavailable weather conditions are safe.

Risk segment hourly forecasts are based on the forecast at the segment's starting checkpoint.

### Weather provider statuses

- `AVAILABLE`
- `REQUEST_FAILED`
- `RESPONSE_FAILED`
- `INVALID_DATA`

Weather forecast failures are represented in the successful analysis response through provider and assessment statuses when route calculation itself succeeds.

### Error responses

| HTTP status | Meaning |
| --- | --- |
| `400 Bad Request` | Request validation failed. |
| `502 Bad Gateway` | TomTom request, response or route normalization failed. |
| `503 Service Unavailable` | Required provider configuration is unavailable. |

Validation errors return field-specific details.

Provider failures return a generic message so internal provider details are not exposed through the API.

## External services

### TomTom Routing API

Used to calculate truck routes and alternative routes based on the submitted origin, destination and departure time.

The application requests truck routing and up to two additional alternatives. The API key is supplied through `TOMTOM_API_KEY`.

### Open-Meteo Forecast API

Used to retrieve hourly weather forecasts for route checkpoints.

The application requests:

- Temperature
- Wind speed
- Rain
- Showers
- Snowfall
- Precipitation probability
- Visibility
- Weather codes

Weather values are normalized into the units expected by the application's risk assessment logic.

The application batches forecast locations, with a maximum of 20 locations per request.

## Running tests

Run the complete test suite:

```bash
python -m pytest
```

Run Django's system checks:

```bash
python manage.py check
```

The test suite covers:

- API request validation and response mapping
- Provider clients and provider error handling
- Route normalization and geometry
- Checkpoint generation
- Weather normalization and forecast matching
- Risk classification
- Route risk aggregation
- Route recommendation rules

## Data and persistence

The route-analysis workflow is stateless with respect to route results:

- Route requests are processed independently.
- Route analysis results are not stored.
- Weather and routing information are retrieved from external providers.
- The application does not require a database to store route-analysis results.

Django is currently configured to use SQLite as its default database. Django's built-in admin, authentication and session components are also included in the project. The SQLite configuration should not be treated as persistent storage in a serverless deployment.

## Deployment

Vercel is being evaluated as the hosting platform for the Django API, alongside the Next.js frontend.

Vercel provides a Python runtime that supports Django applications. However, the application still needs deployment-specific configuration and verification before production use.

The following areas must be addressed during deployment preparation:

- Production `SECRET_KEY` and `DEBUG=False`.
- Production `ALLOWED_HOSTS`.
- The deployed frontend origin in `CORS_ALLOWED_ORIGINS`.
- Secure configuration of the TomTom API key.
- Django's production security settings.
- Static-file handling, if required.
- The Django SQLite configuration and built-in admin/authentication components.
- Serverless function execution limits and provider request timeouts.

Vercel's serverless filesystem is not persistent. If persistent Django database functionality is required, an external database will be needed. The route-analysis workflow itself does not currently persist analysis results.

Deployment instructions will be added after the Vercel configuration has been implemented and tested. The project should not be considered production-deployed until the API endpoints have been verified in the deployed environment.

## Limitations

- Route calculations depend on the availability and correctness of external provider data.
- Weather forecasts are limited by the data returned by Open-Meteo.
- Missing weather data is reported explicitly and may prevent a route from being recommended.
- Route analysis is calculated per request and is not persisted.
- Risk assessments are based on available forecast data and the application's classification rules. They do not guarantee that a route is free from real-world hazards.

---

## Author

### Glory Ayanwola

[LinkedIn](https://linkedin.com/in/ayanwola-glory) · [GitHub](https://github.com/Gloking-Glory)

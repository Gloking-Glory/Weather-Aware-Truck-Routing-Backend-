# Weather-Aware Truck Routing Backend

A Django REST API that evaluates weather-related driving risks across alternative truck routes and recommends a route when the available forecast data supports a complete assessment.

The backend combines truck-routing data from the [TomTom Routing API](https://developer.tomtom.com/routing-api/documentation/routing/calculate-route) with hourly weather forecasts from [Open-Meteo](https://open-meteo.com/). It generates checkpoints along each route, estimates arrival times, matches those times to weather forecasts, classifies weather risks, and calculates route-level risk summaries.

The backend powers the [Weather-Aware Truck Routing frontend](https://github.com/Gloking-Glory/Weather-Aware-Truck-Routing), which is deployed and connected to the production API.

## Live application and API

| Resource | URL |
| --- | --- |
| Production frontend | [Weather-Aware Truck Routing](https://weather-aware-truck-routing-web.vercel.app/) |
| Backend base URL | <https://weather-aware-truck-routing-backend.vercel.app> |
| Health check | <https://weather-aware-truck-routing-backend.vercel.app/api/v1/health/> |
| Route analysis | `POST /api/v1/routes/analyze/` |

The health endpoint confirms that the API is responding. It does not independently verify that TomTom or Open-Meteo is available.

## Repositories

| Project | Repository |
| --- | --- |
| Frontend | [Weather-Aware Truck Routing](https://github.com/Gloking-Glory/Weather-Aware-Truck-Routing) |
| Backend | [Weather-Aware Truck Routing Backend](https://github.com/Gloking-Glory/Weather-Aware-Truck-Routing-Backend-) |

## Features

- Calculates truck routes and up to two alternative routes using TomTom.
- Generates checkpoints at configurable distance intervals.
- Estimates checkpoint arrival times using route travel-time data.
- Retrieves hourly weather forecasts for unique checkpoint locations.
- Matches weather forecasts to checkpoint arrival times.
- Classifies wind, rainfall, and snowfall risks.
- Adjusts wind risk based on cargo weight.
- Builds identifiable route segments with individual GeoJSON geometries.
- Calculates mileage summaries for each risk category.
- Tracks complete, partial, and unavailable weather assessments separately.
- Compares eligible routes using defined risk-ranking rules.
- Identifies when no safe route can be recommended.
- Preserves missing weather information instead of treating it as safe conditions.

## Technology stack

| Technology | Purpose |
| --- | --- |
| Python 3.14 | Backend runtime |
| Django 5.2 | Web framework |
| Django REST Framework | REST API and request validation |
| django-cors-headers | Cross-origin request handling |
| django-environ | Environment variable management |
| HTTPX | External HTTP requests |
| TomTom Routing API | Truck routes and alternatives |
| Open-Meteo Forecast API | Hourly weather forecasts |
| Pytest | Automated testing |
| pytest-django | Django test integration |
| respx | HTTPX request mocking |
| Ruff | Linting and formatting |
| Vercel | Deployment platform |

Dependency version ranges are defined in `requirements.txt`. The `.python-version` file specifies Python `3.14`.

## Architecture

The backend separates API handling, external provider communication, domain logic, and service orchestration.

### Request processing

A route-analysis request follows this sequence:

1. **Request validation:** Django REST Framework validates the submitted locations, departure time, cargo weight, and sampling interval.
2. **Route calculation:** The TomTom client requests truck routes and available alternatives.
3. **Route normalization:** Provider route data is converted into the backend's internal route representation.
4. **Checkpoint generation:** Checkpoints are generated along each route using the requested sampling interval. The origin and destination are always included.
5. **Arrival-time estimation:** Route progress data is used to estimate the arrival time at each checkpoint.
6. **Weather retrieval:** Open-Meteo provides hourly forecasts for unique checkpoint coordinates. Shared locations are requested only once, and large location collections are split into batches.
7. **Forecast matching:** Forecast samples are matched to each checkpoint's estimated arrival time and the following 48 hours.
8. **Risk assessment:** Wind, rain, and snow risks are classified using the forecast data and submitted cargo weight.
9. **Segment analysis:** Each pair of consecutive checkpoints defines a route segment. The assessment at the starting checkpoint determines that segment's risk.
10. **Route comparison:** Eligible routes are compared using the recommendation rules.
11. **Response serialization:** The result is converted into the public JSON response.

### Application layers

| Layer | Responsibility |
| --- | --- |
| `api/` | Request validation, HTTP handling, URL routing, and response serialization |
| `clients/` | TomTom and Open-Meteo HTTP communication and provider response normalization |
| `domain/` | Route geometry, checkpoints, forecasts, weather normalization, risk classification, and recommendations |
| `services/` | Coordinates the complete route-analysis workflow |

The route-analysis workflow is calculated per request. Route-analysis results are not persisted.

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
│   ├── migrations/
│   │   └── __init__.py
│   ├── services/
│   │   └── analysis.py
│   ├── admin.py
│   ├── apps.py
│   ├── models.py
│   ├── tests.py
│   └── views.py
├── tests/
│   ├── api/
│   │   ├── test_response_mapping.py
│   │   ├── test_serializers.py
│   │   └── test_views.py
│   ├── clients/
│   │   ├── test_open_meteo.py
│   │   ├── test_tomtom.py
│   │   └── test_tomtom_normalizer.py
│   ├── domain/
│   │   ├── test_forecast.py
│   │   ├── test_risk.py
│   │   ├── test_route_geometry.py
│   │   ├── test_route_recommendation.py
│   │   ├── test_route_risk.py
│   │   └── test_weather.py
│   └── services/
│       └── test_analysis.py
├── weather_aware_truck_routing/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── .env.example
├── .gitignore
├── .python-version
├── manage.py
├── pytest.ini
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.14
- pip
- Git
- A TomTom API key
- Internet access for TomTom and Open-Meteo requests

Open-Meteo does not require an API key for the forecast endpoint currently used by this application.

## Local setup

### 1. Clone the repository

```powershell
git clone https://github.com/Gloking-Glory/Weather-Aware-Truck-Routing-Backend-.git

cd Weather-Aware-Truck-Routing-Backend-
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use the appropriate execution policy for your environment or activate the virtual environment through another supported method.

### 3. Install dependencies

```powershell
python -m pip install --upgrade pip

python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create a local `.env` file from the example:

```powershell
Copy-Item .env.example .env
```

Update `.env`:

```env
SECRET_KEY=your_django_secret_key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

TOMTOM_API_KEY=your_tomtom_api_key

CORS_ALLOWED_ORIGINS=http://localhost:3000
```

### Environment variables

| Variable | Required | Description |
| --- | --- | --- |
| `SECRET_KEY` | Yes | Django secret key. |
| `DEBUG` | No | Enables or disables Django debug mode. Defaults to `False` when omitted. |
| `ALLOWED_HOSTS` | Production | Comma-separated hostnames permitted by Django. |
| `TOMTOM_API_KEY` | For route analysis | API key used for TomTom truck-route calculations. |
| `CORS_ALLOWED_ORIGINS` | Production | Comma-separated frontend origins permitted to make cross-origin requests. |

Important configuration details:

- `SECRET_KEY` must be provided.
- `DEBUG` defaults to `False`.
- In development mode, the default allowed hosts are `localhost` and `127.0.0.1`.
- In production, `ALLOWED_HOSTS` must be configured explicitly.
- In production, `CORS_ALLOWED_ORIGINS` must be configured explicitly.
- Hostnames in `ALLOWED_HOSTS` do not include a scheme.
- Origins in `CORS_ALLOWED_ORIGINS` include the scheme, such as `https://`.
- `TOMTOM_API_KEY` defaults to an empty value in settings, but a valid key is required for route calculations.
- Open-Meteo does not require an environment variable or API key.

Keep `.env` out of version control. Never commit real API keys or production secrets.

### 5. Apply Django migrations

```powershell
python manage.py migrate
```

### 6. Run the development server

```powershell
python manage.py runserver
```

The API will be available at:

```text
http://127.0.0.1:8000
```

### 7. Run the health check

Open:

```text
http://127.0.0.1:8000/api/v1/health/
```

Expected response:

```json
{
  "status": "healthy",
  "service": "weather-aware-truck-routing"
}
```

## API documentation

All application endpoints are prefixed with `/api/v1/`.

### Health check

**GET `/api/v1/health/`**

Returns the application's health status.

Successful response: `200 OK`

```json
{
  "status": "healthy",
  "service": "weather-aware-truck-routing"
}
```

This endpoint checks that the API is responding. It does not perform live checks against TomTom or Open-Meteo.

### Route analysis

**POST `/api/v1/routes/analyze/`**

Calculates available truck routes and evaluates weather-related risks along each route.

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
  "departure_time": "2026-12-15T08:00:00+01:00",
  "load_weight_lbs": 25000,
  "sampling_interval_miles": 25
}
```

The locations and departure time are illustrative. Submit valid coordinates and a timezone-aware departure time appropriate to the journey. A valid request does not guarantee that Open-Meteo will provide all forecast samples for the requested journey period. See [Forecast matching and availability](#forecast-matching-and-availability).

#### Request fields

| Field | Type | Description and validation |
| --- | --- | --- |
| `origin` | Object | Starting location. |
| `origin.name` | String | Required; maximum 120 characters. |
| `origin.latitude` | Number | Required; between -90 and 90. |
| `origin.longitude` | Number | Required; between -180 and 180. |
| `destination` | Object | Destination location. |
| `destination.name` | String | Required; maximum 120 characters. |
| `destination.latitude` | Number | Required; between -90 and 90. |
| `destination.longitude` | Number | Required; between -180 and 180. |
| `departure_time` | ISO 8601 datetime | Required; must include timezone information. |
| `load_weight_lbs` | Integer | Required; minimum value is 1. |
| `sampling_interval_miles` | Integer | Required; allowed values are `10`, `25`, and `50`. |

Additional validation rules:

- Origin and destination must have different coordinates.
- Coordinates must be finite numbers.
- Latitude and longitude must remain within their valid geographic ranges.
- Departure time must be timezone-aware. Examples include `Z` and `+01:00`.
- Unknown request fields are rejected.
- Sampling intervals outside `10`, `25`, and `50` miles are rejected.

The serializer does not enforce a maximum or minimum departure date based on Open-Meteo's forecast coverage. Date acceptance is request validation; forecast availability is determined separately by the data returned by the provider.

#### Successful response

A successful route-analysis request returns `200 OK`.

The response has the following top-level structure:

| Field | Description |
| --- | --- |
| `analysis_status` | Overall route recommendation status. |
| `recommended_route_id` | ID of the recommended route, or `null` when no recommendation is available. |
| `weather_provider_status` | Overall status of the weather provider response. |
| `routes` | Available routes and their analysis data. |

Each route contains:

| Field | Description |
| --- | --- |
| `id` | Route identifier, such as `route-1`. |
| `name` | Display name, such as `Route 1`. |
| `distance_miles` | Total route distance in miles. |
| `duration_minutes` | Estimated journey duration in minutes. |
| `geometry` | Route geometry represented as a GeoJSON `LineString`. |
| `risk_summary_miles` | Mileage grouped by risk category and assessment coverage. |
| `risk_segments` | Individual route segments, their geometry, risk levels, and hourly risk forecasts. |
| `checkpoints` | Checkpoint locations, estimated arrival times, weather information, and forecast assessments. |

#### Route geometry

Both route and segment geometries use the GeoJSON `LineString` format.

Coordinates follow the GeoJSON order:

```text
[longitude, latitude]
```

A route segment includes:

- A unique segment ID, such as `route-1-segment-0`.
- Starting and ending checkpoint indexes.
- Starting and ending mileage boundaries.
- Segment distance.
- Segment GeoJSON geometry.
- Risk level and assessment status.
- Hourly risk forecasts from its starting checkpoint.

Each segment is assessed using the weather assessment at its starting checkpoint. The final checkpoint is used for arrival assessment and recommendation eligibility.

#### Checkpoint data

Each checkpoint contains:

- `checkpoint_index`
- `distance_miles`
- `latitude`
- `longitude`
- `estimated_arrival_time`
- `forecast_status`
- `available_forecast_hours`
- `missing_forecast_hours`
- `weather_sample_time`
- `risk_level`
- `risk_assessment_status`
- `weather`
- `forecasts`

The `weather` field contains the arrival-time weather sample when available. It is `null` when no arrival sample is available.

Each available forecast entry contains:

- `forecast_hour`
- `estimated_time`
- `sample_time`
- `weather`
- `risk`

The risk object contains:

- `wind_risk`
- `rain_risk`
- `snow_risk`
- `overall_risk`
- `assessment_status`

Missing weather factors are represented as `null`.

#### Weather data fields

An available weather sample can contain:

| Field | Unit or meaning |
| --- | --- |
| `sample_time` | UTC forecast sample timestamp |
| `temperature_f` | Temperature in Fahrenheit |
| `wind_speed_mph` | Wind speed in miles per hour |
| `rain_inches` | Hourly rain accumulation in inches |
| `showers_inches` | Hourly shower accumulation in inches |
| `rainfall_inches` | Combined rain and shower accumulation in inches |
| `snowfall_inches` | Hourly snowfall accumulation in inches |
| `precipitation_probability_percent` | Precipitation probability as a percentage |
| `visibility_meters` | Visibility in meters |
| `weather_code` | Weather condition code |

## Risk assessment rules

The backend classifies three weather factors:

- Wind speed
- Rainfall
- Snowfall

The overall risk is the most severe known factor among the available assessments.

Risk levels are:

| Level | Severity score |
| --- | --- |
| `LOW` | 0 |
| `MODERATE` | 1 |
| `HIGH` | 2 |
| `SEVERE` | 3 |
| `NO_TRAVEL` | 4 |

### Wind risk thresholds

Wind speed is measured in miles per hour.

| Wind speed | Base risk |
| --- | --- |
| Below 25 mph | `LOW` |
| 25 to below 35 mph | `MODERATE` |
| 35 to below 45 mph | `HIGH` |
| 45 to below 55 mph | `SEVERE` |
| 55 mph or above | `NO_TRAVEL` |

### Rain risk thresholds

Rain risk is calculated using the combined hourly rain and shower accumulation, measured in inches.

| Combined rainfall | Risk |
| --- | --- |
| Below 0.10 inches | `LOW` |
| 0.10 to below 0.25 inches | `MODERATE` |
| 0.25 to below 0.50 inches | `HIGH` |
| 0.50 to 1.00 inches, inclusive | `SEVERE` |
| Above 1.00 inches | `NO_TRAVEL` |

Both rain and shower values must be available to calculate the combined rainfall value. If either is missing, the combined rainfall assessment is unavailable.

### Snow risk thresholds

Snowfall is measured in inches after conversion from the Open-Meteo value.

| Snowfall | Risk |
| --- | --- |
| Below 0.5 inches | `LOW` |
| 0.5 to below 1.0 inches | `MODERATE` |
| 1.0 to below 2.0 inches | `HIGH` |
| 2.0 to 3.0 inches, inclusive | `SEVERE` |
| Above 3.0 inches | `NO_TRAVEL` |

### Cargo-weight adjustments

Cargo weight modifies wind-risk classification.

| Wind speed | Cargo weight | Result |
| --- | --- | --- |
| 55 mph or above | Any valid cargo weight | `NO_TRAVEL` |
| 45 to below 55 mph | Above 30,000 lbs | `NO_TRAVEL` |
| 45 to below 55 mph | 30,000 lbs or below | `SEVERE` |
| 35 to below 45 mph | Above 40,000 lbs | `SEVERE` |
| 35 to below 45 mph | 40,000 lbs or below | `HIGH` |

The cargo comparisons are strict greater-than checks. A cargo weight exactly equal to 30,000 lbs or 40,000 lbs does not trigger the corresponding adjustment.

Cargo weight does not modify the rainfall or snowfall thresholds.

### Missing weather data

Weather factors can be available independently.

- `COMPLETE`: all three required risk factors are available.
- `PARTIAL`: at least one factor is available, but one or more other factors are missing.
- `UNAVAILABLE`: none of the required risk factors can be assessed.

A partial assessment retains known risk information. However, missing weather data is never treated as zero or automatically classified as `LOW`.

An unavailable assessment has a `null` overall risk.

## Forecast matching and availability

The backend evaluates the estimated arrival time at each checkpoint and the following 48 hours.

This gives up to 49 expected hourly forecast samples per checkpoint:

- Forecast hour `0` represents the checkpoint's estimated arrival time.
- Forecast hour `1` represents one hour after arrival.
- Forecast hour `48` represents 48 hours after arrival.

**Accepting a departure date does not guarantee that Open-Meteo can supply all the requested forecast hours.**

The request serializer checks that `departure_time` is a valid timezone-aware datetime. It does not check whether the selected date falls within Open-Meteo's available forecast period.

The Open-Meteo client requests hourly data for the calculated journey window. The actual data returned depends on the provider's available forecasts for the requested dates and locations. The provider may not return every expected hour.

Consequently:

- A valid route-analysis request may have incomplete weather coverage.
- A checkpoint can have a `PARTIAL` or `UNAVAILABLE` forecast status.
- A route can return successfully without being eligible for a recommendation.
- The frontend should use the returned assessment and recommendation statuses rather than assume that an accepted departure date means complete forecast coverage.

The application does not hard-code a guaranteed forecast horizon. Availability is determined by the provider response.

### Hourly matching

Checkpoint arrival times are rounded up to the next UTC hour for forecast matching.

If the estimated arrival time is already exactly on an hourly boundary, it remains unchanged.

The API preserves both:

- `estimated_time`: the checkpoint's estimated time or forecast offset.
- `sample_time`: the actual UTC timestamp of the matched provider sample.

The backend does not substitute a later weather sample when an expected forecast hour is missing.

### Forecast statuses

| Status | Meaning |
| --- | --- |
| `COMPLETE` | All 49 expected hourly samples are available. |
| `PARTIAL` | At least one expected sample is available, but some are missing. |
| `UNAVAILABLE` | No expected hourly samples are available. |

`available_forecast_hours` contains the number of matched samples.

`missing_forecast_hours` contains the forecast offsets for which no matching sample was found.

Unavailable samples are omitted from the `forecasts` array and recorded in `missing_forecast_hours`.

### Forecast retrieval window

The Open-Meteo request covers the earliest checkpoint arrival through the latest checkpoint arrival plus 48 hours.

Unique checkpoint coordinates are collected across all routes to avoid requesting the same location more than once.

The client batches requests into groups of up to 20 locations.

### Preceding-hour precipitation data

Open-Meteo's hourly precipitation, rain, showers, and snowfall accumulation variables represent accumulation over the preceding hour.

The backend uses:

- Rain plus showers for rainfall risk.
- Snowfall converted from centimetres to inches for snow risk.

Missing or invalid weather values remain unavailable rather than being interpreted as zero.

## Route summaries

Each route includes a `risk_summary_miles` object.

| Field | Description |
| --- | --- |
| `low_miles` | Mileage assessed as `LOW`. |
| `moderate_miles` | Mileage assessed as `MODERATE`. |
| `high_miles` | Mileage assessed as `HIGH`. |
| `severe_miles` | Mileage assessed as `SEVERE`. |
| `no_travel_miles` | Mileage assessed as `NO_TRAVEL`. |
| `partially_assessed_miles` | Mileage with incomplete weather-factor assessments. |
| `unavailable_miles` | Mileage without a usable risk assessment. |
| `average_risk_score` | Mileage-weighted average severity score for completely assessed mileage. |
| `assessment_status` | Overall route-segment assessment status. |

Only completely assessed segments contribute to risk-category mileage and the average risk score.

Partially assessed and unavailable mileage are tracked separately.

The average risk score is calculated using the severity scores:

- `LOW` = 0
- `MODERATE` = 1
- `HIGH` = 2
- `SEVERE` = 3
- `NO_TRAVEL` = 4

The score is weighted by the distance of each completely assessed segment. It is `null` when there is no completely assessed mileage.

A known `NO_TRAVEL` hazard can still exclude a route from recommendation even when its segment assessment is partial. In that situation, the known hazard remains relevant to route eligibility even though that segment's mileage is not added to the fully assessed `no_travel_miles` summary.

## Route recommendation rules

The backend recommends a route only when the available data supports a complete assessment.

### Recommendation statuses

| Status | Meaning |
| --- | --- |
| `RECOMMENDED` | A fully assessed eligible route has been selected. |
| `NO_SAFE_ROUTE` | Every available route has a known `NO_TRAVEL` hazard. |
| `INSUFFICIENT_DATA` | No route is eligible for recommendation, but the available data does not establish that every route is unsafe. |

### Route eligibility

A route is excluded from recommendation if it has a known `NO_TRAVEL` hazard.

This applies even when the hazard is found in a partially assessed segment.

A route is eligible only when:

- Its route-segment summary is `COMPLETE`.
- Every segment assessment is `COMPLETE`.
- Every segment has a known risk level.
- Its arrival checkpoint assessment is `COMPLETE`.

Incomplete assessments cannot establish that a route is safe.

### Ranking eligible routes

Eligible routes are ranked in the following order:

1. Minimise `SEVERE` mileage.
2. Minimise `HIGH` mileage.
3. Minimise average risk score.
4. Prefer the shorter journey duration.

`NO_TRAVEL` is an exclusion rule, not a ranking preference.

If every route has a known `NO_TRAVEL` hazard, the result is `NO_SAFE_ROUTE`.

If no route qualifies but not every route is known to be unsafe, the result is `INSUFFICIENT_DATA`.

## External services

### TomTom Routing API

The backend uses the TomTom Routing API to calculate truck routes.

The request includes:

- Origin and destination coordinates.
- Departure time.
- Truck travel mode.
- A maximum of two alternative routes.
- Route geometry and travel-time information.

The API key is supplied through `TOMTOM_API_KEY`.

TomTom route data is normalized before checkpoint generation and risk analysis.

Official documentation: [TomTom Calculate Route API](https://developer.tomtom.com/routing-api/documentation/routing/calculate-route).

### Open-Meteo Forecast API

The backend uses the Open-Meteo Forecast API to retrieve hourly weather data for route checkpoints.

The requested hourly variables are:

- Temperature
- Wind speed
- Rain
- Showers
- Snowfall
- Precipitation probability
- Visibility
- Weather code

The API request uses:

- Temperature in Fahrenheit.
- Wind speed in miles per hour.
- Precipitation in inches.
- UTC/GMT forecast timestamps.

Open-Meteo forecast requests do not require an API key for the endpoint currently used by this application.

Official documentation: [Open-Meteo Forecast API](https://open-meteo.com/en/docs).

## Error handling

### HTTP status codes

| Status | Meaning |
| --- | --- |
| `200 OK` | Health check or route analysis completed successfully. |
| `400 Bad Request` | Request validation failed. |
| `502 Bad Gateway` | TomTom request, response, or route normalization failed. |
| `503 Service Unavailable` | Required provider configuration is unavailable. |
| `500 Internal Server Error` | An unexpected, unhandled server-side error occurred while processing the request. |

Validation errors return field-specific details.

Provider configuration and TomTom processing failures return a generic error response rather than exposing internal provider details.

An HTTP `500` indicates that the backend encountered an unexpected error it did not handle through its normal error responses. It is different from the expected provider failures handled by the application.

For unexpected `500` responses, check the backend deployment logs for the underlying exception. The API does not expose internal exception details in its production response.

### Weather provider statuses

Expected Open-Meteo retrieval failures are handled by the route-analysis service and represented separately in the successful route-analysis response when route calculation itself succeeds.

| Status | Meaning |
| --- | --- |
| `AVAILABLE` | Weather data was retrieved and normalized without a location-level data error. |
| `REQUEST_FAILED` | An Open-Meteo HTTP request failed. |
| `RESPONSE_FAILED` | The provider response could not be accepted or did not match the expected structure. |
| `INVALID_DATA` | One or more location forecasts contained invalid data. |

A weather provider failure does not automatically turn missing weather conditions into safe conditions. The affected checkpoint assessments remain partial or unavailable.

## Testing

The project uses Pytest, pytest-django, and respx.

Run the complete test suite:

```powershell
python -m pytest
```

Run Django system checks:

```powershell
python manage.py check
```

Run Ruff linting:

```powershell
ruff check .
```

Check Ruff formatting:

```powershell
ruff format --check .
```

The test suite covers the API, provider clients, domain logic, and analysis service, including:

- Request validation.
- API response serialization.
- TomTom route handling and normalization.
- Open-Meteo requests and response validation.
- Route geometry and checkpoint generation.
- Forecast matching and missing forecast handling.
- Weather normalization.
- Wind, rain, and snow risk classification.
- Cargo-weight adjustments.
- Route risk aggregation.
- Route recommendation rules.

These commands are provided for local verification. Their inclusion does not imply that they have been executed successfully in a particular environment.

## Deployment

The backend is deployed on Vercel.

**Production URL**

```text
https://weather-aware-truck-routing-backend.vercel.app
```

**Health endpoint**

```text
https://weather-aware-truck-routing-backend.vercel.app/api/v1/health/
```

### Production environment variables

Configure the following environment variables in the Vercel project settings:

| Variable | Production configuration |
| --- | --- |
| `SECRET_KEY` | A securely generated Django secret key. |
| `DEBUG` | `False` |
| `ALLOWED_HOSTS` | The deployed backend hostname and any other active backend hostnames. |
| `TOMTOM_API_KEY` | A valid TomTom API key. |
| `CORS_ALLOWED_ORIGINS` | The exact deployed frontend origin or origins. |

Example values for the backend hostname:

```env
DEBUG=False
ALLOWED_HOSTS=weather-aware-truck-routing-backend.vercel.app
```

`CORS_ALLOWED_ORIGINS` must contain the actual frontend deployment origin, not the backend URL. Include the scheme and do not add a trailing path.

The production frontend origin is:

```text
https://weather-aware-truck-routing-web.vercel.app
```

Configure it in Vercel as:

```env
CORS_ALLOWED_ORIGINS=https://weather-aware-truck-routing-web.vercel.app
```

If additional frontend deployment origins are used, include them as comma-separated values.

### Production security

When `DEBUG=False`, the Django settings require explicit production values for:

- `ALLOWED_HOSTS`
- `CORS_ALLOWED_ORIGINS`

The production settings also enable:

- HTTPS proxy awareness through `SECURE_PROXY_SSL_HEADER`.
- HTTPS redirection through `SECURE_SSL_REDIRECT`.
- Secure session cookies.
- Secure CSRF cookies.
- Content-type sniffing protection.
- Clickjacking protection through `X_FRAME_OPTIONS`.

The Django WSGI application entry point is:

```text
weather_aware_truck_routing.wsgi.application
```

Vercel project and runtime settings should be maintained in the Vercel project configuration. The repository does not contain a checked-in `vercel.json` deployment manifest.

### Deployment verification

After deployment or a production configuration change:

1. Confirm that the Vercel deployment completes successfully.
2. Open the production health endpoint.
3. Confirm that the endpoint returns HTTP `200` and the expected health response.
4. Confirm that the frontend origin is included in `CORS_ALLOWED_ORIGINS`.
5. Submit a valid route-analysis request from the frontend.
6. Confirm that the response contains the expected analysis structure.
7. Check Vercel logs if the API returns an unexpected error.

A successful health check confirms that the API responds. It does not prove that TomTom routing, Open-Meteo forecasts, or a complete route analysis are working.

## Data, persistence, and limitations

### Data persistence

The route-analysis workflow does not persist analysis results.

- Each request is processed independently.
- Route analysis results are not stored.
- Routing data comes from TomTom.
- Weather forecasts come from Open-Meteo.

Django is configured with SQLite as its default database. Django's built-in admin, authentication, session, and related components are included in the project. The route-analysis workflow itself does not depend on storing analysis results in that database.

SQLite should not be treated as persistent storage in a serverless deployment.

### Limitations

- Route calculations depend on TomTom availability and returned route data.
- Weather assessments depend on the availability and quality of Open-Meteo forecasts.
- An accepted departure date does not guarantee that the provider can return all expected forecast samples.
- Missing weather data may prevent a route from being recommended.
- Forecast availability is limited to the forecast data returned by the provider.
- Route risk classifications follow the application's defined thresholds and do not guarantee that a route is free from real-world hazards.
- A successful API response does not necessarily mean a route recommendation is available. The response may report `NO_SAFE_ROUTE` or `INSUFFICIENT_DATA`.

## Data attribution and licensing

### Open-Meteo attribution

This application uses weather data from Open-Meteo.

Where Open-Meteo weather data is displayed, provide the attribution:

[Weather data by Open-Meteo.com](https://open-meteo.com/)

Open-Meteo API data is provided under the [Creative Commons Attribution 4.0 International licence (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).

Attribution should include appropriate credit, a link to the licence, and an indication of whether changes have been made. Attribution must not imply that Open-Meteo endorses this application.

The free hosted Open-Meteo API is restricted to non-commercial use. Commercial use requires an appropriate Open-Meteo subscription or licence. The CC BY 4.0 data licence does not remove the hosted API's separate usage conditions.

References:

- [Open-Meteo API documentation](https://open-meteo.com/en/docs)
- [Open-Meteo Terms of Use](https://open-meteo.com/en/terms)
- [Creative Commons CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### TomTom

Route calculations use the TomTom Routing API.

A valid TomTom API key is required. Refer to the [TomTom Routing API documentation](https://developer.tomtom.com/routing-api/documentation/routing/calculate-route) for API usage and provider terms.

## Author

### Glory Ayanwola

[LinkedIn](https://linkedin.com/in/ayanwola-glory) · [GitHub](https://github.com/Gloking-Glory)

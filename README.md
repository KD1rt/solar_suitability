# Solar Site Suitability Analysis

An ArcGIS Pro geoprocessing tool that identifies and ranks parcels suitable for solar energy development using a weighted multi-criteria suitability model.

The workflow integrates topography, solar radiation, land cover, parcel characteristics, protected lands, and transmission infrastructure to identify candidate locations for utility-scale solar deployment in Wake County, North Carolina.

---

## Project Objective

Develop a repeatable GIS workflow to identify parcels with the highest potential for solar energy development based on environmental, physical, and infrastructure factors.

---

## Analysis Criteria

### Physical Suitability

- Terrain slope
- Solar radiation (GHI)
- Parcel size

### Land Constraints

- Protected lands
- Existing land cover

### Infrastructure Access

- Proximity to transmission lines

---

## Technology Stack

- ArcGIS Pro
- ArcPy
- Spatial Analyst
- Python
- Pandas
- NumPy

---

## Workflow

### 1. Data Preparation

- Load DEM
- Load parcel data
- Load land cover data
- Load transmission infrastructure
- Load protected lands

### 2. Solar Resource Analysis

- Process solar radiation datasets
- Generate solar resource surfaces

### 3. Raster Analysis

- Slope calculation
- Solar radiation classification
- Land cover suitability classification

### 4. Parcel Analysis

- Calculate parcel acreage
- Remove protected parcels
- Calculate transmission line proximity

### 5. Suitability Modeling

Weighted scoring model:

```text
Solar Radiation: 40%
Slope: 30%
Transmission Proximity: 20%
Land Cover: 10%
```

### 6. Ranking

- Calculate composite suitability scores
- Apply filtering thresholds
- Rank candidate parcels

### 7. Outputs

- Ranked parcel feature class
- Suitability score field
- Summary statistics table

---

## Deliverables

The tool generates:

- Final suitable parcel layer
- Parcel suitability rankings
- Summary statistics table
- Solar suitability outputs for mapping and reporting

---

## Skills Demonstrated

- GIS suitability modeling
- ArcPy automation
- Raster analysis
- Spatial statistics
- Multi-criteria decision analysis (MCDA)
- Land suitability assessment
- Geospatial data engineering

---

## Potential Applications

- Renewable energy planning
- Utility-scale solar development
- Land acquisition screening
- Energy infrastructure planning
- Environmental site assessment

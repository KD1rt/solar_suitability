# Goal: Identify and locate possible parcels/areas for green energy 
#       installations (solar panels) in Wake County, North Carolina
#
# This script is designed to run as an ArcGIS Pro Script Tool
#
# Workflow:
#   1. Configuration & Setup
#   2. Data Collection & Loading
#   3. Data Preprocessing (Reprojection, Conversion)
#   4. Raster Analysis (Slope, Solar Radiation, Land Cover)
#   5. Vector Analysis (Parcel Filtering, Proximity Analysis)
#   6. Suitability Scoring & Ranking
#   7. Visualization & Output

def main():
    # 1. IMPORTS & CONFIGURATION
    import arcpy
    import arcpy.sa
    import pandas as pd
    import numpy as np
    import os
    import sys

    try:
        # Enable Spatial Analyst extension
        if arcpy.CheckExtension("Spatial") == "Available":
            arcpy.CheckOutExtension("Spatial")
            arcpy.AddMessage("Spatial Analyst extension checked out successfully")
        else:
            arcpy.AddError("Spatial Analyst Extension is not available")
            sys.exit(1)

        # 2. GET PARAMETERS FROM ARCGIS PRO TOOLBOX
        # Input Datasets (Parameters 0-5)
        dem = arcpy.GetParameterAsText(0)
        parcels = arcpy.GetParameterAsText(1)
        land_cover_data = arcpy.GetParameterAsText(2)
        protected_land_data = arcpy.GetParameterAsText(3)
        wake_transmission_lines = arcpy.GetParameterAsText(4)
        solar_csv_folder = arcpy.GetParameterAsText(5)
        
        # Output Workspace (Parameter 6)
        output_workspace = arcpy.GetParameterAsText(6)
        
        # Configuration Parameters (Parameters 7-9)
        min_acres = float(arcpy.GetParameterAsText(7)) if arcpy.GetParameterAsText(7) else 5.0
        transmission_buffer_miles = float(arcpy.GetParameterAsText(8)) if arcpy.GetParameterAsText(8) else 1.0
        min_suitability_score = int(arcpy.GetParameterAsText(9)) if arcpy.GetParameterAsText(9) else 50
        
        # Validate required parameters
        if not all([dem, parcels, land_cover_data, protected_land_data, 
                   wake_transmission_lines, solar_csv_folder, output_workspace]):
            arcpy.AddError("All input parameters are required")
            sys.exit(1)
        
        arcpy.AddMessage("All parameters validated successfully")
        arcpy.AddMessage(f"Configuration: Min Acres={min_acres}, Buffer={transmission_buffer_miles} miles, Min Score={min_suitability_score}")

        # Set the arcpy environment settings
        arcpy.env.workspace = output_workspace
        arcpy.env.scratchWorkspace = output_workspace
        arcpy.env.overwriteOutput = True
        arcpy.AddMessage(f"Workspace set to: {output_workspace}")

        # Define coordinate systems
        spatial_ref = arcpy.SpatialReference(4326)  # WGS84 for input data
        nc_state_plane = arcpy.SpatialReference(32119)  # NAD 1983 StatePlane North Carolina (meters)

        # 3. PROCESS SOLAR GHI DATA FROM CSV FILES
        arcpy.AddMessage("Processing Solar GHI data from CSV files...")
        location_GHI = []
        
        csv_files = [f for f in os.listdir(solar_csv_folder) if f.endswith('.csv')]
        if not csv_files:
            arcpy.AddError(f"No CSV files found in {solar_csv_folder}")
            sys.exit(1)
        
        arcpy.AddMessage(f"Found {len(csv_files)} CSV files to process")
        
        for csv_file in csv_files:
            try:
                df = pd.read_csv(os.path.join(solar_csv_folder, csv_file), skiprows=[1])
                lat = df['Latitude'].iloc[0]
                lon = df['Longitude'].iloc[0]
                avg_ghi = df['GHI'].mean()
                year = csv_file.split('_')[-1].replace('.csv', '')
            
                location_GHI.append({
                    'Latitude': lat,
                    'Longitude': lon,
                    'Average_GHI': avg_ghi,
                    'Year': year
                })
            except Exception as e:
                arcpy.AddWarning(f"Could not process {csv_file}: {str(e)}")
                continue

        if not location_GHI:
            arcpy.AddError("No valid solar data could be processed from CSV files")
            sys.exit(1)

        solar_df = pd.DataFrame(location_GHI)
        arcpy.AddMessage("Calculating average Solar GHI values...")
        
        # Average by lat/lon
        solar_avg = solar_df.groupby(['Latitude', 'Longitude'])['Average_GHI'].mean().reset_index()
        
        # Save summary CSV
        solar_summary_csv = os.path.join(output_workspace, "solar_ghi_summary.csv")
        solar_avg.to_csv(solar_summary_csv, index=False)
        arcpy.AddMessage(f"Solar summary saved to: {solar_summary_csv}")

        # 4. LOAD INITIAL DATASETS
        arcpy.AddMessage("Loading DEM and setting raster environment...")
        dem_raster = arcpy.Raster(dem)

        # Set Raster Environment based on DEM
        arcpy.env.snapRaster = dem_raster
        arcpy.env.cellSize = dem_raster
        arcpy.env.extent = dem_raster

        # Convert solar CSV to Point feature class
        arcpy.AddMessage("Creating points from Solar CSV data...")
        solar_summary_points = os.path.join(output_workspace, "solar_ghi_points")
        arcpy.management.XYTableToPoint(solar_summary_csv, solar_summary_points, "Longitude", "Latitude", spatial_ref)

        # Convert solar points to Raster
        arcpy.AddMessage("Converting Solar Points to Solar Raster...")
        solar_summary_raster = os.path.join(output_workspace, "solar_ghi_raster.tif")
        arcpy.management.PointToRaster(solar_summary_points, 'Average_GHI', solar_summary_raster, "MEAN", dem_raster.meanCellWidth)

        # Load vector datasets
        arcpy.AddMessage("Loading vector feature classes...")
        wake_parcel_fc = arcpy.management.CopyFeatures(parcels, "wake_parcels")
        protected_land_fc = arcpy.management.CopyFeatures(protected_land_data, "protected_lands")
        transmission_line_fc = arcpy.management.CopyFeatures(wake_transmission_lines, "wake_transmission_lines")

        # Load raster datasets
        arcpy.AddMessage("Loading raster datasets...")
        land_cover_raster = arcpy.Raster(land_cover_data)
        solar_raster = arcpy.Raster(solar_summary_raster)

        # 5. REPROJECT ALL DATASETS TO COMMON COORDINATE SYSTEM
        arcpy.AddMessage("Reprojecting rasters to NC State Plane...")
        reprojected_dem = arcpy.management.ProjectRaster(dem_raster, "reprojected_dem.tif", nc_state_plane)
        land_cover_reprojected = arcpy.management.ProjectRaster(land_cover_raster, "land_cover_reprojected.tif", nc_state_plane)
        solar_reprojected = arcpy.management.ProjectRaster(solar_raster, "solar_reprojected.tif", nc_state_plane)

        # Reproject vector datasets to NC State Plane
        arcpy.AddMessage("Reprojecting vector datasets...")
        wake_parcel_fc_reproject = arcpy.management.Project(wake_parcel_fc, "wake_parcel_nc", nc_state_plane)
        protected_land_fc_reproject = arcpy.management.Project(protected_land_fc, "protected_land_nc", nc_state_plane)
        transmission_line_fc_reproject = arcpy.management.Project(transmission_line_fc, "wake_transmission_lines_nc", nc_state_plane)

        # 5b - CLIP ALL DATA TO PARCEL FEATURES
        arcpy.AddMessage("Clipping DEM data to study area...")
        dem_wake_clip = arcpy.sa.ExtractByMask(reprojected_dem, wake_parcel_fc_reproject)
        dem_wake_clip.save("dem_clipped.tif")

        # 6. RASTER ANALYSIS - SLOPE
        arcpy.AddMessage("Calculating slope from DEM...")
        slope = arcpy.sa.Slope(reprojected_dem, "PERCENT_RISE")

        # Classify slope into categories: 3 = Excellent (0-5%), 2 = Good (5-15%), 
        # 1 = Moderate (15-20%), 0 = Poor (>20%)
        arcpy.AddMessage("Classifying slope for solar suitability...")
        slope_category = Con(slope <= 5, 3, Con(slope <= 15, 2, Con(slope <= 20, 1, 0)))
        slope_category.save("slope_category.tif")

        # 7. RASTER ANALYSIS - SOLAR RADIATION
        arcpy.AddMessage("Classifying solar radiation for solar suitability...")
        solar_category = Con(solar_reprojected >= 6, 3, Con((solar_reprojected >= 4) & (solar_reprojected < 6), 2, Con((solar_reprojected >= 3.5) & (solar_reprojected < 4), 1, 0)))
        solar_category.save("solar_category.tif")

        # 8. RASTER ANALYSIS - LAND COVER
        arcpy.AddMessage("Classifying land cover based on NLCD codes...")
        nlcd_suitability = {
            11: 0, # Water
            12: 0, # Perennial Ice/Snow
            21: 1, # Developed, Open Space
            22: 0, # Developed, Low Intensity
            23: 0, # Developed, Medium intensity
            24: 0, # Developed, High Intensity
            31: 1, # Barren Land
            41: 0, # Deciduous Forest
            42: 0, # Evergreen Forest
            43: 0, # Mixed Forest
            51: 0, # Dwarf Scrub
            52: 1, # Shrub/Scrub
            71: 1, # Grassland/Herbaceous
            72: 0, # Sedge/Herbaceous
            73: 0, # Lichens
            74: 0, # Moss
            81: 1, # Pasture/Hay
            82: 1, # Cultivated Crops
            90: 0, # Woody Wetlands
            95: 0, # Emergent Herbaceous Wetlands
        }
        suitable_codes = [code for code, val in nlcd_suitability.items() if val == 1]
        expression = " OR ".join([f"VALUE = {code}" for code in suitable_codes])
        land_cover_category = Con(land_cover_reprojected, 1, 0, expression)
        land_cover_category.save("land_cover_category.tif")

        # 9. VECTOR ANALYSIS - PARCEL PREPROCESSING
        arcpy.AddMessage("Processing parcel data...")
        existing_fields = [f.name for f in arcpy.ListFields(wake_parcel_fc_reproject)]
        
        if "PARCEL_ACRES" not in existing_fields:
            arcpy.AddMessage("Adding PARCEL_ACRES field...")
            arcpy.management.AddField(wake_parcel_fc_reproject, "PARCEL_ACRES", "DOUBLE")
        
        arcpy.AddMessage("Calculating parcel acreage...")
        arcpy.management.CalculateField(wake_parcel_fc_reproject, "PARCEL_ACRES", "!shape.area@acres!", "PYTHON3")
        
        arcpy.AddMessage(f"Filtering parcels >= {min_acres} acres...")
        suitable_parcels_fc = arcpy.analysis.Select(wake_parcel_fc_reproject, "suitable_parcels_size_filtered", f"PARCEL_ACRES >= {min_acres}")
        
        # Get count of filtered parcels
        parcel_count = int(arcpy.management.GetCount(suitable_parcels_fc)[0])
        arcpy.AddMessage(f"Found {parcel_count} parcels meeting size criteria")
        
        # 10. VECTOR ANALYSIS - EXCLUSION ZONES
        # Identify parcels that intersect with protected lands
        # Add PROTECTED_FLAG field (1 = protected, 0 = not protected)
        arcpy.AddMessage("Step 10: Identifying protected land exclusion zones...")
        protected_parcels_fc = os.path.join(output_workspace, "protected_parcel")
        
        # Spatial join from the size-filtered parcels (not all parcels)
        arcpy.analysis.SpatialJoin(
            suitable_parcels_fc,  # Start from size-filtered parcels
            protected_land_fc_reproject,
            protected_parcels_fc,
            join_type="LEFT",
            match_option="INTERSECT"
        )
        
        # Add PROTECTED_FLAG field if it doesn't exist
        existing_fields = [f.name for f in arcpy.ListFields(protected_parcels_fc)]
        if "PROTECTED_FLAG" not in existing_fields:
            arcpy.management.AddField(protected_parcels_fc, "PROTECTED_FLAG", "SHORT")
        
        # Calculate PROTECTED_FLAG: 1 if GAP_Sts <= 2, else 0
        arcpy.management.CalculateField(
            protected_parcels_fc,
            "PROTECTED_FLAG",
            "1 if !GAP_Sts! is not None and !GAP_Sts! <= 2 else 0",
            "PYTHON3"
        )
        arcpy.AddMessage("Protected land flagging complete")
        
        # Filter out protected parcels using Select (not Intersect)
        suitable_parcels_fc_non_protected = arcpy.analysis.Select(
            protected_parcels_fc,
            "suitable_parcels_non_protected",
            "PROTECTED_FLAG = 0"
        )
        
        non_protected_count_parcels = int(arcpy.management.GetCount(suitable_parcels_fc_non_protected)[0])
        arcpy.AddMessage(f"{non_protected_count_parcels} parcels remain after excluding protected lands")

        suitable_parcels_fc = suitable_parcels_fc_non_protected

        # 11. VECTOR ANALYSIS - TRANSMISSION LINE PROXIMITY
        arcpy.AddMessage("Step 11: Calculating transmission line proximity...")

        # Calculate distance from each parcel to nearest transmission line
        arcpy.analysis.Near(
            suitable_parcels_fc,
            transmission_line_fc_reproject
        )

        # Add TRANSMISSION_DIST field and copy the distance values
        existing_fields = [f.name for f in arcpy.ListFields(suitable_parcels_fc)]
        if "TRANSMISSION_DIST" not in existing_fields:
            arcpy.management.AddField(suitable_parcels_fc, "TRANSMISSION_DIST", "DOUBLE")

        arcpy.management.CalculateField(
            suitable_parcels_fc,
            "TRANSMISSION_DIST",
            "!NEAR_DIST!",
            "PYTHON3"
        )

        # Convert distance to miles (easier to read than meters)
        if "TRANSMISSION_DIST_MILES" not in existing_fields:
            arcpy.management.AddField(suitable_parcels_fc, "TRANSMISSION_DIST_MILES", "DOUBLE")

        arcpy.management.CalculateField(
            suitable_parcels_fc,
            "TRANSMISSION_DIST_MILES",
            "!TRANSMISSION_DIST! / 1609.34",
            "PYTHON3"
        )
        
        # Categorize parcels by distance (0-3 scale, like slope and solar)
        # 3 = Close (best), 2 = Medium, 1 = Far, 0 = Very Far (worst)
        transmission_buffer_meters = transmission_buffer_miles * 1609.34

        if "TRANSMISSION_CATEGORY" not in existing_fields:
            arcpy.management.AddField(suitable_parcels_fc, "TRANSMISSION_CATEGORY", "SHORT")

        # Simple if-else logic: closer = higher score
        arcpy.management.CalculateField(
            suitable_parcels_fc,
            "TRANSMISSION_CATEGORY",
            f"3 if !TRANSMISSION_DIST! <= {transmission_buffer_meters} else (2 if !TRANSMISSION_DIST! <= {transmission_buffer_meters * 2} else (1 if !TRANSMISSION_DIST! <= {transmission_buffer_meters * 3} else 0))",
            "PYTHON3"
        )
        arcpy.AddMessage("Transmission line proximity calculation complete")    

        # ======================================================================
        # 12. COMBINE RASTER STATISTICS WITH PARCELS
        # ======================================================================
        # Use ZonalStatisticsAsTable to calculate mean slope per parcel
        # Use ZonalStatisticsAsTable to calculate mean solar radiation per parcel
        # Use ZonalStatisticsAsTable to calculate land cover suitability per parcel
        # Join these statistics back to the parcel feature class
        arcpy.AddMessage("Step 12: Calculating zonal statistics for parcels...")
        
        # Calculate mean slope category for each parcel
        slope_stats_table = os.path.join(output_workspace, "slope_stats_table")
        arcpy.sa.ZonalStatisticsAsTable(
            suitable_parcels_fc,
            "OBJECTID",
            slope_category,
            slope_stats_table,
            "DATA",
            "MEAN"
        )
        arcpy.AddMessage("Zonal Statistics for slope calculated")
        
        # Calculate mean solar category for each parcel
        solar_stats_table = os.path.join(output_workspace, "solar_stats_table")
        arcpy.sa.ZonalStatisticsAsTable(
            suitable_parcels_fc,
            "OBJECTID",
            solar_category,
            solar_stats_table,
            "DATA",
            "MEAN"
        )
        arcpy.AddMessage("Zonal Statistics for solar calculated")

        # Calculate land cover suitability for each parcel
        land_cover_stats_table = os.path.join(output_workspace, "land_cover_stats_table")
        arcpy.sa.ZonalStatisticsAsTable(
            suitable_parcels_fc,
            "OBJECTID",
            land_cover_category,
            land_cover_stats_table,
            "DATA",
            "MEAN"
        )
        arcpy.AddMessage("Zonal Statistics for land cover calculated")

        # Join statistics back to parcels
        arcpy.AddMessage("Joining statistics back to parcels...")
        arcpy.management.JoinField(suitable_parcels_fc, "OBJECTID", slope_stats_table, "OBJECTID", ["MEAN"])
        arcpy.management.AlterField(suitable_parcels_fc, "MEAN", new_field_name="SLOPE_MEAN", new_field_alias="Mean Slope Category")

        arcpy.management.JoinField(suitable_parcels_fc, "OBJECTID", solar_stats_table, "OBJECTID", ["MEAN"])
        arcpy.management.AlterField(suitable_parcels_fc, "MEAN", new_field_name="SOLAR_MEAN", new_field_alias="Mean Solar Category")

        arcpy.management.JoinField(suitable_parcels_fc, "OBJECTID", land_cover_stats_table, "OBJECTID", ["MEAN"])
        arcpy.management.AlterField(suitable_parcels_fc, "MEAN", new_field_name="LANDCOVER_MEAN", new_field_alias="Mean Land Cover Category Suitability")
        
        arcpy.AddMessage("Zonal statistics join complete")

        # ======================================================================
        # 13. CALCULATE SUITABILITY SCORES
        # ======================================================================
        # Add SUITABILITY_SCORE field to parcel feature class
        # Define weighting scheme: Solar (40%), Slope (30%), Proximity (20%), Land Cover (10%)
        # Normalize all factors to same scale (0-100)
        # Create a Python function in CalculateField that applies your weighting formula
        # Set score to 0 for parcels in protected areas (use PROTECTED_FLAG)
        arcpy.AddMessage("Step 13: Calculating weighted suitability scores...")

        existing_fields = [f.name for f in arcpy.ListFields(suitable_parcels_fc)]
        if "SUITABILITY_SCORE" not in existing_fields:
            arcpy.management.AddField(suitable_parcels_fc, "SUITABILITY_SCORE", "DOUBLE")
        
        # Define the weighting calculation function
        code_block = """
def calculate_suitability(solar_mean, slope_mean, transmission_cat, landcover_mean, protected_flag):
    # If protected, score is 0
    if protected_flag == 1:
        return 0
    
    # Handle None values (shouldn't happen, but defensive coding)
    if solar_mean is None:
        solar_mean = 0
    if slope_mean is None:
        slope_mean = 0
    if transmission_cat is None:
        transmission_cat = 0
    if landcover_mean is None:
        landcover_mean = 0
    
    # Normalize each factor to 0-100 scale
    solar_score = (solar_mean / 3.0) * 100  # Max category is 3
    slope_score = (slope_mean / 3.0) * 100  # Max category is 3
    transmission_score = (transmission_cat / 3.0) * 100  # Max category is 3
    landcover_score = landcover_mean * 100  # Already 0-1 scale (percentage suitable)
    
    # Apply weights and calculate total score
    total_score = (solar_score * 0.40) + (slope_score * 0.30) + (transmission_score * 0.20) + (landcover_score * 0.10)
    
    return round(total_score, 2)
"""
        
        arcpy.management.CalculateField(
            suitable_parcels_fc,
            "SUITABILITY_SCORE",
            "calculate_suitability(!SOLAR_MEAN!, !SLOPE_MEAN!, !TRANSMISSION_CATEGORY!, !LANDCOVER_MEAN!, !PROTECTED_FLAG!)",
            "PYTHON3",
            code_block
        )
        arcpy.AddMessage("Suitability scores calculated and assigned")

        # ======================================================================
        # 14. RANK AND FILTER TOP PARCELS
        # ======================================================================
        # Filter parcels by minimum suitability score threshold (use min_suitability_score parameter)
        # Sort parcels by suitability score (descending)
        # Add SUITABILITY_RANK field
        # Assign rank numbers to parcels (1 = best, 2 = second best, etc.)
        arcpy.AddMessage("Step 14: Ranking and filtering top parcels...")

        arcpy.AddMessage(f"Filtering parcels with SUITABILITY_SCORE >= {min_suitability_score}...")
        ranked_parcels_fc = os.path.join(output_workspace, "suitable_parcels_ranked")
        arcpy.analysis.Select(
            suitable_parcels_fc,
            ranked_parcels_fc,
            f"SUITABILITY_SCORE >= {min_suitability_score}"
        )

        filtered_count = int(arcpy.management.GetCount(ranked_parcels_fc)[0])
        arcpy.AddMessage(f"{filtered_count} parcels remain after applying suitability score filter")

        # Add SUITABILITY_RANK field before updating it
        arcpy.management.AddField(ranked_parcels_fc, "SUITABILITY_RANK", "LONG")
        
        arcpy.AddMessage("Assigning suitability ranks...")
        with arcpy.da.UpdateCursor(
            ranked_parcels_fc, 
            ["SUITABILITY_SCORE", "SUITABILITY_RANK"], 
            sql_clause=(None, 'ORDER BY SUITABILITY_SCORE DESC')
        ) as cursor:
            rank = 1
            for row in cursor:
                row[1] = rank
                cursor.updateRow(row)
                rank += 1

        arcpy.AddMessage(f"Ranked {filtered_count} parcels by suitability score")

        # ======================================================================
        # 15. CREATE FINAL OUTPUT
        # ======================================================================
        # Create final suitable parcels feature class
        # Use arcpy.management.CopyFeatures() to create a clean final output
        arcpy.AddMessage("Step 15: Creating final output feature class...")
        final_parcels_output = os.path.join(output_workspace, "suitable_parcels_final")
        arcpy.management.CopyFeatures(ranked_parcels_fc, final_parcels_output)

        arcpy.AddMessage(f"Final suitable parcels feature class created at: {final_parcels_output}")
        
        # Set output parameters so ArcGIS Pro displays the results
        arcpy.SetParameterAsText(10, final_parcels_output)  
        
        # ======================================================================
        # 16. SUMMARY STATISTICS
        # ======================================================================
        # Count total suitable parcels
        # Calculate mean, median, min, max suitability scores
        # Generate summary table
        arcpy.AddMessage("Step 16: Generating summary statistics...")
        
        # Collect statistics from final parcels
        scores = []
        total_acres = 0.0

        with arcpy.da.SearchCursor(final_parcels_output, ["SUITABILITY_SCORE", "PARCEL_ACRES"]) as cursor:
            for row in cursor:
                scores.append(row[0])
                total_acres += row[1]
        
        # Calculate statistics
        if len(scores) > 0:
            mean_score = np.mean(scores)
            median_score = np.median(scores)
            min_score = np.min(scores)
            max_score = np.max(scores)
            std_score = np.std(scores)
        else:
            mean_score = median_score = min_score = max_score = std_score = 0

        # Create summary table
        summary_table_output = os.path.join(output_workspace, "suitability_summary_stats")
        arcpy.management.CreateTable(output_workspace, "suitability_summary_stats")
        
        # Add fields to the summary table
        arcpy.management.AddField(summary_table_output, "Statistic", "TEXT", field_length=50)
        arcpy.management.AddField(summary_table_output, "Value", "DOUBLE")
        
        # Insert summary statistics
        with arcpy.da.InsertCursor(summary_table_output, ["Statistic", "Value"]) as cursor:
            cursor.insertRow(["Total Suitable Parcels", len(scores)])
            cursor.insertRow(["Total Suitable Acres", round(total_acres, 2)])
            cursor.insertRow(["Mean Suitability Score", round(mean_score, 2)])
            cursor.insertRow(["Median Suitability Score", round(median_score, 2)])
            cursor.insertRow(["Min Suitability Score", round(min_score, 2)])
            cursor.insertRow(["Max Suitability Score", round(max_score, 2)])
            cursor.insertRow(["Std Dev Suitability Score", round(std_score, 2)])

        arcpy.AddMessage("Summary Statistics generated:")
        arcpy.AddMessage(f" - Total Suitable Parcels: {len(scores)}")
        arcpy.AddMessage(f" - Total Suitable Acres: {round(total_acres, 2)}")
        arcpy.AddMessage(f" - Mean Suitability Score: {round(mean_score, 2)}")
        arcpy.AddMessage(f" - Median Suitability Score: {round(median_score, 2)}")
        arcpy.AddMessage(f" - Score Range: {round(min_score, 2)} - {round(max_score, 2)}")

        # Set summary table output parameter
        arcpy.SetParameterAsText(11, summary_table_output)
        
        # ======================================================================
        # END OF YOUR WORK
        # ======================================================================
        
        arcpy.AddMessage("=" * 60)
        arcpy.AddMessage("Solar Site Suitability Analysis Complete!")
        arcpy.AddMessage(f"Final Parcels: {final_parcels_output}")
        arcpy.AddMessage(f"Summary Table: {summary_table_output}")
        arcpy.AddMessage("=" * 60)
        
    except arcpy.ExecuteError:
        arcpy.AddError(arcpy.GetMessages(2))
        sys.exit(1)
    except Exception as e:
        arcpy.AddError(f"An unexpected error occurred: {str(e)}")
        import traceback
        arcpy.AddError(traceback.format_exc())
        sys.exit(1)
    finally:
        # Return Spatial Analyst license
        if arcpy.CheckExtension("Spatial") == "CheckedOut":
            arcpy.CheckInExtension("Spatial")
            arcpy.AddMessage("Spatial Analyst extension returned")

if __name__ == "__main__":
    main()
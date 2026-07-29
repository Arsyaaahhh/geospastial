import pandas as pd
import geopandas as gpd

def process_spatial_join(df: pd.DataFrame, polygon_gdf: gpd.GeoDataFrame) -> pd.DataFrame:
    """
    Perform a spatial join between the dataframe (points) and the loaded polygon geojson.
    """
    df = df.copy()
    
    df_valid = df.dropna(subset=['Lat', 'Long']).copy()
    
    cols_to_keep = ["nmsls", "idsubsls", "geometry", "nmkec", "nmdesa"]
    existing_cols = [col for col in cols_to_keep if col in polygon_gdf.columns]
    if "geometry" not in existing_cols:
        existing_cols.append("geometry")
        
    for col in existing_cols:
        if col != "geometry" and col not in df.columns:
            df[col] = None
            
    if "nmsls" in df.columns:
        df = df.rename(columns={"nmsls": "nama_sls"})

    if df_valid.empty:
        return df

    points = gpd.GeoDataFrame(
        df_valid,
        geometry=gpd.points_from_xy(df_valid['Long'], df_valid['Lat']),
        crs="EPSG:4326"
    )
    
    # Drop columns from points that would conflict with polygon_gdf columns
    conflict_cols = [c for c in existing_cols if c != 'geometry'] + ['nama_sls']
    points = points.drop(columns=[c for c in conflict_cols if c in points.columns])
    
    if polygon_gdf.crs != points.crs:
        polygon_gdf = polygon_gdf.to_crs(points.crs)
        
    hasil = gpd.sjoin(
        points,
        polygon_gdf[existing_cols],
        how="left",
        predicate="within"
    )
    
    if "geometry" in hasil.columns:
        hasil = hasil.drop(columns=["geometry"])
    if "index_right" in hasil.columns:
        hasil = hasil.drop(columns=["index_right"])
        
    if "nmsls" in hasil.columns:
        hasil = hasil.rename(columns={"nmsls": "nama_sls"})
        
    update_cols = [c for c in hasil.columns if c in df.columns and c not in ["Lat", "Long", "geometry"]]
    for col in update_cols:
        df.loc[hasil.index, col] = hasil[col]
        
    return df

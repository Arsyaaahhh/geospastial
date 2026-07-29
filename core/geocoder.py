import pandas as pd
from geopy.geocoders import ArcGIS
from geopy.exc import GeocoderTimedOut
import time

def process_geocoding(df: pd.DataFrame, progress_callback=None) -> pd.DataFrame:
    """
    Process the dataframe to find latitude and longitude based on address.
    """
    geolocator = ArcGIS()
    
    # Ensure Lat and Long columns exist
    # Standardize column names if lat/long exist
    col_lower = {str(c).lower(): c for c in df.columns}
    
    if 'Lat' not in df.columns:
        if 'lat' in col_lower:
            df = df.rename(columns={col_lower['lat']: 'Lat'})
        elif 'latitude' in col_lower:
            df = df.rename(columns={col_lower['latitude']: 'Lat'})
        else:
            df['Lat'] = None
            
    if 'Long' not in df.columns:
        if 'long' in col_lower:
            df = df.rename(columns={col_lower['long']: 'Long'})
        elif 'longitude' in col_lower:
            df = df.rename(columns={col_lower['longitude']: 'Long'})
        elif 'lon' in col_lower:
            df = df.rename(columns={col_lower['lon']: 'Long'})
        else:
            df['Long'] = None

    # Clean up Lat and Long strings like "112,5" to "112.5"
    if 'Lat' in df.columns and df['Lat'].dtype == object:
        df['Lat'] = pd.to_numeric(df['Lat'].astype(str).str.replace(',', '.').replace(['nan', 'None', ''], [None, None, None]), errors='coerce')
    if 'Long' in df.columns and df['Long'].dtype == object:
        df['Long'] = pd.to_numeric(df['Long'].astype(str).str.replace(',', '.').replace(['nan', 'None', ''], [None, None, None]), errors='coerce')

        
    total_rows = len(df)
    
    for index, row in df.iterrows():
        if progress_callback:
            progress_callback(index + 1, total_rows)
            
        # Skip if already has coordinates
        if pd.notna(row.get('Lat')) and pd.notna(row.get('Long')):
            continue

        alamat_domisili = str(row.get('alamat_prelist', '')) if pd.notna(row.get('alamat_prelist')) else ''
        kecamatan = str(row.get('KEC', '')) if pd.notna(row.get('KEC')) else ''
        desa = str(row.get('desa', '')) if pd.notna(row.get('desa')) else ''
        sls = str(row.get('nama_sls', '')) if pd.notna(row.get('nama_sls')) else ''
        
        # parts = [p.strip() for p in [alamat_domisili, kecamatan[5:], desa[5:], sls] if p.strip() and p.strip().lower() != 'nan']
        parts = [p.strip() for p in [alamat_domisili, kecamatan[5:]] if p.strip() and p.strip().lower() != 'nan']

        
        if not parts:
            continue
            
        alamat = ", ".join(parts)
        
        try:
            # Sleep to respect rate limits if needed (ArcGIS is more lenient than Nominatim but good practice)
            time.sleep(0.5) 
            
            search_query = f"{alamat}, Surabaya, Indonesia"
                
            location = geolocator.geocode(search_query, timeout=10)
            
            if not location and search_query != alamat:
                location = geolocator.geocode(alamat, timeout=10)
            
            if location:
                lat, lon = location.latitude, location.longitude
                # Rough bounding box for Surabaya
                if -7.5 <= lat <= -7.1 and 112.5 <= lon <= 112.9:
                    df.at[index, 'Lat'] = lat
                    df.at[index, 'Long'] = lon
                    
        except GeocoderTimedOut:
            pass
        except Exception as e:
            print(f"Geocoding Error: {e}")
            
    return df

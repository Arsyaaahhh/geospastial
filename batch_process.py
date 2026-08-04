import os
import sys
import pandas as pd
import geopandas as gpd
from core.geocoder import process_geocoding
from core.spatial_join import process_spatial_join

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(CURRENT_DIR)
GEOJSON_PATH = os.path.join(BASE_DIR, "Final_SLS_202513578.geojson")
EXCEL_PATH = os.path.join(CURRENT_DIR, "Data SPK 15 Juli 2026.xlsx")

def main():
    if len(sys.argv) < 2:
        print("Penggunaan: python batch_process.py <nama_file_excel.xlsx>")
        sys.exit(1)
        
    input_file = sys.argv[1]
    output_file = input_file.replace(".xlsx", "_auto_accept.xlsx")
    
    if not os.path.exists(input_file):
        print(f"Error: File {input_file} tidak ditemukan!")
        sys.exit(1)
        
    print(f"[*] Membaca data dari {input_file}...")
    df = pd.read_excel(input_file)
    
    # 1. Geocoding
    print("[*] Memulai Geocoding (pencarian Lat/Long)...")
    def progress(idx, total):
        if idx % 10 == 0 or idx == total:
            print(f"    Geocoding: {idx}/{total} baris diproses...")
            
    df = process_geocoding(df, progress_callback=progress)
    
    # 2. Load GeoJSON & Master Excel
    print("[*] Membaca GeoJSON master...")
    polygon_gdf = gpd.read_file(GEOJSON_PATH)
    
    print("[*] Membaca Excel master untuk data Pengawas/Pencacah...")
    try:
        df_excel = pd.read_excel(EXCEL_PATH)
        df_excel['idsubsls'] = df_excel['idsubsls'].astype(str)
        df_excel = df_excel.drop_duplicates(subset=['idsubsls'])
        
        polygon_gdf = polygon_gdf.merge(
            df_excel[['idsubsls', 'email_pengawas', 'Nama Pengawas', 'email_pencacah', 'Nama Pencacah']], 
            on='idsubsls', 
            how='left'
        )
    except Exception as e:
        print(f"Warning: Gagal membaca {EXCEL_PATH}. Error: {e}")
    
    # 3. Spatial Join (Auto Accept)
    print("[*] Memulai Spatial Join (Auto-Accept posisi GeoJSON)...")
    df = process_spatial_join(df, polygon_gdf)
    
    # 4. Save
    print(f"[*] Menyimpan hasil ke {output_file}...")
    df.to_excel(output_file, index=False)
    print("[*] Selesai! Anda dapat memeriksa file hasilnya.")

if __name__ == "__main__":
    main()

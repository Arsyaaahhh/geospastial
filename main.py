import os
import io
import pandas as pd
import geopandas as gpd
from pydantic import BaseModel
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from contextlib import asynccontextmanager

# Paths
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(CURRENT_DIR)
GEOJSON_PATH = os.path.join(BASE_DIR, "Final_SLS_202513578.geojson")
EXCEL_PATH = os.path.join(CURRENT_DIR, "Data SPK 15 Juli 2026.xlsx")

# Global variable to store the pre-loaded geojson
polygon_gdf = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global polygon_gdf
    print(f"Loading GeoJSON data from {GEOJSON_PATH}...")
    try:
        polygon_gdf = gpd.read_file(GEOJSON_PATH)
        print("GeoJSON loaded successfully.")
        
        # Load Excel file and merge
        try:
            print(f"Loading Excel data from {EXCEL_PATH}...")
            df_excel = pd.read_excel(EXCEL_PATH)
            
            # Ensure idsubsls is string for merging
            df_excel['idsubsls'] = df_excel['idsubsls'].astype(str)
            
            # Drop duplicates to prevent geometry multiplication
            df_excel = df_excel.drop_duplicates(subset=['idsubsls'])
            
            polygon_gdf = polygon_gdf.merge(
                df_excel[['idsubsls', 'email_pengawas', 'Nama Pengawas', 'email_pencacah', 'Nama Pencacah']], 
                on='idsubsls', 
                how='left'
            )
            print("Excel data merged successfully.")
        except Exception as ex:
            print(f"Failed to load or merge Excel: {ex}")
            
    except Exception as e:
        print(f"Failed to load GeoJSON: {e}")
        polygon_gdf = gpd.GeoDataFrame() # Fallback to empty if it fails
    yield
    # Clean up on shutdown
    polygon_gdf = None

app = FastAPI(lifespan=lifespan)
templates_dir = os.path.join(os.path.dirname(__file__), "templates")
templates = Jinja2Templates(directory=templates_dir)

class LocationRequest(BaseModel):
    lat: float
    lng: float

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")

@app.post("/search_location")
async def search_location(req: LocationRequest):
    if polygon_gdf is None or polygon_gdf.empty:
        raise HTTPException(status_code=500, detail="Master GeoJSON data is not available.")
        
    try:
        # Create a single point GeoDataFrame
        point = gpd.points_from_xy([req.lng], [req.lat])
        point_gdf = gpd.GeoDataFrame(geometry=point, crs="EPSG:4326")
        
        # Perform spatial join
        # Convert CRS if necessary
        poly_gdf = polygon_gdf
        if poly_gdf.crs != point_gdf.crs:
            poly_gdf = poly_gdf.to_crs(point_gdf.crs)
            
        match = gpd.sjoin(point_gdf, poly_gdf, how="inner", predicate="within")
        
        if match.empty:
            return JSONResponse(status_code=404, content={"status": "not_found", "message": "Lokasi tidak ditemukan dalam area."})
            
        # Take the first match
        result = match.iloc[0].to_dict()
        
        kecamatan = result.get("nmkec", "")
        desa = result.get("nmdesa", "")
        sls = result.get("nmsls", result.get("nama_sls", ""))
        val_subsls = result.get("idsubsls", "")
        subsls = str(val_subsls) if val_subsls != "" and pd.notna(val_subsls) else ""
        email_pengawas = result.get("email_pengawas", "")
        nama_pengawas = result.get("Nama Pengawas", "")
        email_pencacah = result.get("email_pencacah", "")
        nama_pencacah = result.get("Nama Pencacah", "")
        
        # Optional: Format the raw dictionary to handle non-serializable objects if needed
        # Just grab string versions for safety
        raw_data = {str(k): str(v) for k, v in result.items() if k not in ["geometry", "index_right"]}
        
        return {
            "status": "success",
            "data": {
                "kecamatan": kecamatan,
                "desa": desa,
                "sls": sls,
                "subsls": subsls,
                "email_pengawas": email_pengawas if pd.notna(email_pengawas) else "-",
                "nama_pengawas": nama_pengawas if pd.notna(nama_pengawas) else "-",
                "email_pencacah": email_pencacah if pd.notna(email_pencacah) else "-",
                "nama_pencacah": nama_pencacah if pd.notna(nama_pencacah) else "-",
                "raw": raw_data
            }
        }
        
    except Exception as e:
        print(f"Error processing location: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    # pyrefly: ignore [missing-import]
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

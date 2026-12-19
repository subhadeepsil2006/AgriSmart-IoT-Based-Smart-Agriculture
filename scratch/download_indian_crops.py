import os
import shutil
from bing_image_downloader import downloader

# Target directory
target_dir = r"c:\Projects\SmartAgri\datasets\plant_disease_raw\raw\color"

# Dictionary of class names to search queries
queries = {
    "Rice___Brown_Spot": "rice leaf brown spot disease",
    "Rice___Healthy": "healthy green rice field leaf close up",
    "Wheat___Yellow_Rust": "wheat yellow rust leaf disease",
    "Wheat___Healthy": "healthy green wheat leaf close up"
}

print("Starting automatic dataset generation for Indian crops...")

for folder_name, query in queries.items():
    print(f"Downloading images for {folder_name}...")
    output_path = os.path.join(target_dir, folder_name)
    
    # Download 20 images per class for a quick training run
    downloader.download(
        query, 
        limit=20,  
        output_dir=target_dir, 
        adult_filter_off=True, 
        force_replace=False, 
        timeout=60, 
        verbose=False
    )
    
    # Bing downloader creates a folder named after the query, we need to rename it to our class name
    query_folder = os.path.join(target_dir, query)
    if os.path.exists(query_folder):
        if os.path.exists(output_path):
            # If target exists, move files there
            for file in os.listdir(query_folder):
                try:
                    shutil.move(os.path.join(query_folder, file), os.path.join(output_path, file))
                except Exception as e:
                    pass
            os.rmdir(query_folder)
        else:
            os.rename(query_folder, output_path)

print("Dataset generation complete!")

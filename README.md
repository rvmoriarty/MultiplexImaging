# Multiplex Imaging of Nonhuman Primate Tissues 

Repository for code used for file conversion (Leica Image Format to OME-TIFF), image registration and nuclear/cellular segmentation of images used for multiplex imaging of NHP tissues. Important note: file conversion and VALIS registration require *DIFFERENT* environments due to package incompatibilities. Both environment files will be provided here. Most of the code here is run either in the terminal or on Northwestern University's Quest Computing Cluster.  

## File Conversion:

BEFORE BEGINNING: ensure that your files are named appropriately. The file conversion script renames the channels based on the file name. If the file name is formatted improperly, either the script will fail or your image channels will be named incorrectly. Names must be formatted as such: Animal_Tissue_Section_ImgID_Antibody1.Clone.Conjugate_Antibody2.Clone.Conjugate_Antibody3.Clone.Conjugate_R{d} 

1. Create conda environment from .yml 
2. Initialize conda environment for file conversion (conda activate lif_conversion) 
3. Navigate to the directory containing all your .lif files (cd path/to/dir) 
4. Run lif_to_tif.py script (python lif_to_tif.py *Merged.lif)


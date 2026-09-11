# Multiplex Imaging of Nonhuman Primate Tissues 

Repository for code used for file conversion (Leica Image Format to OME-TIFF), image registration and nuclear/cellular segmentation of images used for multiplex imaging of NHP tissues. Important note: file conversion and VALIS registration require **DIFFERENT** environments due to package incompatibilities. Both environment files will be provided here. Most of the code here is run either in the terminal or on Northwestern University's Quest Computing Cluster.  

All of these scripts should be runnable on laptop, but the registration can be computationally intense and may be better performed on the server. An example SLURM submission script and Quest submission directions are also provided. 

## File Conversion:

BEFORE BEGINNING: ensure that your files are named appropriately. The file conversion script renames the channels based on the file name. If the file name is formatted improperly, either the script will fail or your image channels will be named incorrectly. This applies to the .lif file itself _**AND**_ the images within the file. If the images are left as "R1" only, the channels will not be named appropriately and images will be written over. Names **must** be formatted as such: 

Animal_Tissue_Section_ImgID_Antibody1.Clone.Conjugate_Antibody2.Clone.Conjugate_Antibody3.Clone.Conjugate_R{d}  (Make sure that the word "Bleach" is somewhere in the file name for bleached files - this is important)

The entire "Antibody1.Clone.Conjugate" string is what the channel will be named in the generated ome.tiff. The order of antibodies listed must match the order in which the channels were imaged (if the Cy5 channel is imaged first, list the Cy5/APC/AF647-conjugated antibody first, etc). The script names the channels in the order your list them. DAPI does NOT need to be listed. Having all three aspects of the name is important, both to reduce the possibility of errors introduced and for downstream analyses/scripts. If only two antibodies are used (for whatever reason), you still need three channel names in the file name - label the empty channel as something like "Empty.Empty.PE". If the script doesn't detect three channel names, it will still convert the image, but the channels will be named with the ImgID and the laser name (ex. img001_Cy5, img001_Cy3, img001_FITC). 

ImgID is a three-digit number that is generated during image acquisition. The DAPI only (first) image should have the ImgID 001, the first cycle stained image should be 002, the first cycle bleached image should be 003, and so on. 

1. Create conda environment from .yml 
2. Initialize conda environment for file conversion (conda activate lif_conversion) 
3. Navigate to the directory containing all your .lif files (cd path/to/dir) 
4. Run lif_to_tif.py script (python lif_to_tif.py list_of_files)
     - The only argument this script takes is a list of files to convert. Using the "*" regex is the easiest way to make this list. If you only want to convert a single file, place only that file's path  

Files will be written to the working directory. The script will only convert files that end in "Merged". One file will be written per image within the .lif file. 

## Image Registration using VALIS - Terminal Version 
This script requires more work to get set up appropriately. [VALIS](https://valis.readthedocs.io/en/latest/) itself requires Apache Maven, which is used for Java runtime environments (important for reading in whole-slide images). Depending on how you install VALIS itself, this might be easy, this might be hard. Choose your own adventure. See [their documentation](https://valis.readthedocs.io/en/latest/installation.html) for details. 

1. Move all files you want to register (and only those files) into a single directory. The script will try to register everything in that directory. 
2. Initialize conda environment for valis registration (conda activate valis_env)
3. Navigate to the directory with your files (cd /path/to/dir)
4. Run the register_with_valis.py script (python register_with_valis.py path/to/input_dir path/to/result_dir output_filename.ome.tiff):

This script can take a while to run and be computationally complex. There are additional parameters that can be adjusted (see the script file itself for details). Once complete, you will have a results folder containing additional folders, your registered image, and a metadata file describing what was run. 

Registration Outputs:
1. output_filename_metadata.json
2. output_filename.ome.tiff
3. valis_registration.log 
4. data: folder containing a summary spreadsheet of alignment resutls and a pickled version of the registrar that can be unpickled and used later.
5. masks: folder containing the images with outlines of the registration mask drawn around them 
6. overlaps: folder containing thumbnails of how the images would look if stacked without registration and how they look after registration 
7. processed: folder containing thumbnails of the processed images
8. rigid_registration: folder containing the thumbnails of how each image looks after performing rigid registration 

## Image Registration using VALIS - Quest Version 
You need to have a Quest allocation prior to starting. It's easy to get, you just have to ask. You will also need access to the Globus File Transfer system to move the image files between Quest's storage and FSMResfiles. These files can be HUGE and add up quickly (do not download/upload on your home internet) - Globus is the fastest way to transfer them. You will need to generate a shell script (.sh) to submit your SLURM job. You can submit jobs using either the Quest OnDemand site or through the terminal using ssh. See the example submission script for details. 
   
## Nuclear Segmentation and Cell Intensity Calculations - Terminal Version 
This script performs nuclear segmentation using [Cellpose-SAM](https://cellpose.readthedocs.io/en/latest/index.html), expands masks, and calculates pixel intensity statistics for all cells and non-DAPI channels. The only required inputs are the final, registered OME-TIFF and the output path where you would like the resulting CSV saved to. The segmentation file itself is saved as a numpy array, and two CSVs are generated - one describing the channels and indices and one containing the cell intensity statistics. 





import os, re
import numpy as np
from bioio import BioImage
import bioio_lif
import SimpleITK as sitk
import tifffile
import argparse

def derive_channel_names(filename):
    import os
    """
    Extracts channel names from multiplex IF filenames.

    Assumes:
      - Filename contains a section number (e.g. "002") before channel definitions
      - Channel definitions are underscore-separated, may include dots inside
      - Ends with a run token like "R1_t00"
    """
    fname = os.path.splitext(os.path.basename(filename))[0]
    parts = fname.split("_")
    
    # find the section index (e.g. "002")
    section_idx = None
    for i, p in enumerate(parts):
        if p.isdigit() and len(p) == 3:  # section IDs are purely numeric
            section_idx = i
            break
    if section_idx is None:
        raise ValueError(f"No numeric section ID found in: {filename}")

    # collect channel parts until run/cycle token
    channel_parts = []
    for p in parts[section_idx+1:]:
        if re.match(r"R\d+|ICC|Mer", p):  # stop before run token
            break
        
        if (len(p) > 1):
        	channel_parts.append(p)

    channel_parts = [ch for ch in channel_parts if not re.search("Bleach", ch)]
    
    if("Bleach" in filename):
        channel_parts = [f'Bleach-{ch}' for ch in channel_parts]
        print(channel_parts)
   
    channel_parts.append("DAPI")
    if len(channel_parts) < 3: # If it's a bleached or DAPI only image
        channel_parts = channel_parts + ["Cy5", "TRITC", "FITC"] 
    # Ensure DAPI is last if present
    if any(ch.upper() == "DAPI" for ch in channel_parts):
        channel_parts = [ch for ch in channel_parts if ch.upper() != "DAPI"] + ["DAPI"]

    if len(channel_parts) != 4:
        print(f'There are not four channels present in list {channel_parts}. Defaulting to section index + fluor.')
        channel_parts = ["img_" + parts[section_idx] + "_" + ch for ch in ["Cy5", "TRITC", "FITC"]] + ["DAPI"]
    
    return channel_parts

def determine_pyramid_levels(npy_data, target_size=512):
    import math
    N = math.ceil(math.log2(np.max(npy_data.shape)/target_size))
    total_levels = N + 1
    return total_levels 

def lif_to_tif(lif_file):
    import numpy as np
    import tifffile 
    import re 
    import os
    from bioio import BioImage
    import bioio_lif

    print(f'Beginning {os.path.basename(lif_file)}')
    img = BioImage(lif_file, reader=bioio_lif.Reader)
    print(f'Scenes present: {img.scenes}')
    for scene in img.scenes:
        if "Mer" in scene:
            img.set_scene(scene)
            data_arr = np.asarray(img.get_image_data()).copy()
            channel_list = derive_channel_names(lif_file) 
            tif_file = os.path.join(os.path.dirname(lif_file), scene + ".ome.tiff")
            print(f'Writing .lif file as {os.path.basename(tif_file)} with dimensions {data_arr.shape} and channels {channel_list} using tifffile')
            with tifffile.TiffWriter(tif_file, bigtiff=True, ome=True) as tif:
                metadata={'unit':'um',
                          'axes': 'TCZYX',
                          'Channel': [{'Name': ch} for ch in channel_list],
                          'PhysicalSizeX':img.physical_pixel_sizes.X,
                          'PhysicalSizeXUnit':'µm',
                          'PhysicalSizeY':img.physical_pixel_sizes.Y,
                          'PhysicalSizeYUnit':'µm'
                          }
                options=dict(photometric='minisblack',
                            tile=(128,128))
                
                #tif.write(data_arr,metadata=metadata,  **options, )
                pyramid_levels = determine_pyramid_levels(data_arr)
                print(f'    Using {pyramid_levels} pyramid levels.')
                
                tif.write(data_arr, subifds=pyramid_levels,resolution=(1e4/img.physical_pixel_sizes.Y, 1e4/img.physical_pixel_sizes.X), metadata=metadata,**options,)
                for level in range(pyramid_levels):
                    mag = 2 ** (level+1)
                    print(f'       Writing pyramid level {level}')
                    tif.write(data_arr[..., ::mag,::mag],
                             subfiletype=1,
                             resolution=(1e4/mag/img.physical_pixel_sizes.Y, 1e4/mag/img.physical_pixel_sizes.X), **options, )
        else: 
            print(f"{scene} is not a merged image. Skipping. ")
def main():
		parser = argparse.ArgumentParser()
		parser.add_argument("image_dir", nargs="+", help="Input .lif files")
		#parser.add_argument("--pyramid_levels", type=int, default=4, help="Adjust number of pyramid levels")
		
		args = parser.parse_args()
		
		for file in args.image_dir:
			lif_to_tif(lif_file=file)
		
if __name__ == "__main__":
    main()
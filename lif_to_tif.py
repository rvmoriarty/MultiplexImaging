"""
Python script designed to run on NU's Quest, converting the Leica Image Format (.lif) images that come off of the Thunder during the Multiplex Imaging protocol. 

LIF files are scanned for the computationally cleared, stitched versions of region images (image names ending in "ICC_Merged.lif"), converted into pyramidal OME-TIFFs using BioImage/bioio_lif and tifffile, and channels are renamed based on image names. Each LIF file contains acquisition metadata, which is extracted and written to a CSV file, reporting the intensity (%) and exposure (s) used to acquire each image. Aside being good for record keeping, this data is designed to be further incorporated into the calculation of pixel intensities for individual markers and cells. 

Generative AI was used minimally to aid in writing functions to extract acquisition data from the LIF files and their metadata headers. 

Written and tested by Ryan V. Moriarty, last edited December 2026. 
"""


import os, re
import numpy as np
from bioio import BioImage
import bioio_lif
import tifffile
import argparse
import pandas as pd

def derive_channel_names(scene_name):
	"""
	Extracts channel names from MxIF filenames present in the scene name (the name of a given image within the Leica project file) 

	Assumes:
	  - Filename contains a section number (e.g. "002") before channel definitions; this is used to infer the cycle number. Stain cycles should be even (cycle 1 ends in 002, cycle 2 ends in 004, etc) and bleach cycles should be odd (Cycle 1's bleach image ends in 003, C2's bleach image ends in 005, etc). 
	  - Channel definitions are underscore-separated, may include periods or hyphens inside
	  - Ends with a run token like "R1", "ICC", "Mer[ged]", or an identifier noting a change in acquisition parameters from the default
	  
	Bleached images should have their channels named as such by adding the "Bleach-" prefix, hopefully limiting any confusion downstream between stain/bleach names. 
	
	In the instance that there are weird typos and the script doesn't find three channel names, it defaults to the channel names and the section index (ex. "002"), which can be edited later. This could definitely be improved, but was added as a quick-and-dirty way to keep the script from breaking. 
	"""
	fname = scene_name
	parts = fname.split("_") 

	# find the section index (e.g. "002")
	section_idx = None
	for i, p in enumerate(parts):
		if p.isdigit() and len(p) == 3:	 # section IDs are purely numeric
			section_idx = i
			break
	if section_idx is None:
		raise ValueError(f"No numeric section ID found in: {filename}")

	stop_tokens = (r'R\d+', r'ICC', r'Mer', r'\d+-\d+ms') # collect channel parts until run/cycle token
	channel_parts = []
	for p in parts[section_idx+1:]:
		if any(re.match(pattern, p) for pattern in stop_tokens):  # stop before run token
			break
		if len(p) > 1:
			channel_parts.append(p)

	channel_parts = [ch for ch in channel_parts if not re.search("Bleach", ch, flags=re.IGNORECASE)]
	channel_parts.append("DAPI")
	if len(channel_parts) < 3: # If it's a bleached or DAPI only image
		channel_parts = channel_parts + ["Cy5", "TRITC", "FITC"]

	# Ensure DAPI is last if present
	if any(ch.upper() == "DAPI" for ch in channel_parts):
		channel_parts = [ch for ch in channel_parts if ch.upper() != "DAPI"] + ["DAPI"]

	if("Bleach" in scene_name): # Add the "Bleach-" prefix to each channel ID
		channel_parts = [ch if ch == "DAPI" else f'Bleach-{ch}' for ch in channel_parts]

	if len(channel_parts) != 4:
		print(f'There are not four channels present in list {channel_parts}. Defaulting to section index + fluor.')
		channel_parts = ["img_" + parts[section_idx] + "_" + ch for ch in ["Cy5", "TRITC", "FITC"]] + ['DAPI']

	return channel_parts

def determine_pyramid_levels(npy_data, target_size=512):
	 """
	 Given the shape of the image, determine how many pyramid levels should be written.
	 npy_data: a numpy array; used in lif_to_tif from BioImage img.get_image_data()
	 target_size: I picked 512, you could make this smaller if you want. 
	 
	 returns: an integer for total number of pyramid levels to make
	 """
	 import math
	 N = math.ceil(math.log2(np.max(npy_data.shape)/target_size))
	 total_levels = N + 1
	 return total_levels

def get_active_illed(attrib):
	"""
	Extract the active illumination wavelength and intensity from a Leica channel metadata record
	
	stored as a dictionary; could probably get rid of the wavelength part since we really only care about the laser intensity percentage, but could be nice to keep in as a doublecheck  
	"""
	for i in range(4): # For our 4 channel acquisition; this could definitely be made more robust
		active = int(attrib.get(f'ILLEDActiveState{i}'))
		if active == 1: # Binary yes
			wavelength = attrib.get(f'ILLEDWavelength{i}')
			intensity = attrib.get(f'ILLEDIntensity{i}')
			return {'laser_wavelength_nm': wavelength,
				   'laser_intensity_pct':intensity}

	return {'laser_wavelength_nm': None,
			   'laser_intensity_pct': None}

def get_camera_info(attrib):
	"""
	Extract camera information (exposure time) for channels acquired. Also reports Excitation/Emission wavelengths, gain, emission gain, the full camera name, and the name of the fluorochrome. 
	
	Returns a dictionary of these values 
	"""
	return {'exposure_s': float(attrib['ExposureTime']) if "ExposureTime" in attrib else None,
		   'excitation_nm': float(attrib['ExcitationWavelength']) if "ExcitationWavelength" in attrib else None,
		   'emission_nm': float(attrib["EmissionWavelength"]) if "EmissionWavelength" in attrib else None,
		   'gain': float(attrib['Gain']) if "Gain" in attrib else None,
		   'em_gain': float(attrib['EMGain']) if "EMGain" in attrib else None,
		   'camera': attrib.get('FullCameraName'),
		   'fluorochrome': attrib.get('FluoChromeName')}

def get_acquisition_metadata(meta):
	"""
	Using the metadata that is in the LIF's header, extract the channel names, channel number, acquisition ID, exposure time, etc and write it to the 'acquisition_records' list, which is then converted to a Pandas DataFrame so it can be written as a CSV more easily 
	"""
	elements = list(meta.iter())
	acquisition_records = []
	channel_number = 0
	acquisition_id = 0
	acceptable_channel_names = (r'Cy5', r'TRITC', r'FITC', r'DAPI')

	for i, element in enumerate(elements): 
		attrib = element.attrib
		if("UserDefName" in attrib and "ILLEDMaxUsedChannels" in attrib and any(re.match(pattern, attrib.get('UserDefName')) for pattern in acceptable_channel_names)):
			if channel_number % 4 == 0:
				acquisition_id += 1
			channel_index = channel_number % 4
			channel_info = get_active_illed(attrib)
			camera_info = {}
			for j in range(i + 1, len(elements)):
				next_attrib = (elements[j].attrib)
				if('ExposureTime' in next_attrib and "FullCameraName" in next_attrib):
					camera_info = (get_camera_info(next_attrib))
					break
			acquisition_records.append({'acquisition_id': acquisition_id,
									   'channel_index': channel_index,
									   'channel_id': attrib.get('Channel'),
									   'channel_name': attrib.get('UserDefName'),
									   'laser_intensity_pct': channel_info['laser_intensity_pct'],
									   **camera_info})
			channel_number+=1
	acquisition_df = pd.DataFrame(acquisition_records)
	return acquisition_df

def lif_to_tif(lif_file, write_tiff=True):
	"""
	Convert a Leica Image Format (.lif) file to pyramidal OME-TIFF files
	and extract acquisition metadata, combining the above functions. Only the images whose name contain "Mer" are processed; this was done so that it doesn't try to write one OME-TIFF PER TILE.  

	args:
	lif_file : str, path to the Leica .lif file.
	write_tiff : bool, default=True (write OME-TIFF files); write/save acquisition metadata only if False 

	returns a Pandas DataFrame of the acquisition_df as <lif_file>_acquisition_metadata.csv and writes OME-TIFFs to the directory containing your lif_file 

	Standard OME metadata contains: 
		Channel.Name
		Channel.ExcitationWavelength
		Channel.EmissionWavelength
		Plane.ExposureTime

	Leica-specific acquisition metadata are stored in OME-XML
	using MapAnnotation.
	"""
	# tbh idk why the script can't just pull these from the top of the file all the time, so just leave this here as a failsafe 
	import os
	import numpy as np
	import pandas as pd
	import tifffile

	from bioio import BioImage
	import bioio_lif

	if write_tiff:
		print(f"Writing OME-TIFF files for {lif_file}")
	else:
		print(f"Metadata-only mode for {lif_file}")
	print(f"Beginning {os.path.basename(lif_file)}")

	img = BioImage(lif_file,reader=bioio_lif.Reader)
	print(f"Scenes present: {img.scenes}")

	meta = getattr(img.reader, "metadata")
	acquisition_records = get_acquisition_metadata(meta)

	# For each scene present in the project (so each individual region and anything with adjusted acquisition parameters)
	for scene_num, scene in enumerate(img.scenes, start=1): # start=1 means to start numbering at 1, not start at index 1
		if "Mer" not in scene:
			print(f"{scene} is not a merged image. Skipping.")
			continue
		print(f"\nProcessing scene {scene_num}: {scene}")
		img.set_scene(scene)
		data_arr=np.asarray(img.get_image_data()).copy()
		# Determine channel names and print them to the log file/terminal 
		channel_list = derive_channel_names(scene)
		print(f"Channels: {channel_list}")
		
		# For each channel present in your channel list, match up the channel name with the acquisition metadata so we know which set of acquisition parameters belongs to which channel 
		for channel_index, channel_name in enumerate(channel_list):
			mask = ((acquisition_records["acquisition_id"] == scene_num)
				& (acquisition_records["channel_index"] == channel_index))
			acquisition_records.loc[mask, "channel_id"] = channel_name
			acquisition_records.loc[mask,"scene"] = scene
			
			# Match up the region based on region token
			region_match = re.search(r'_R(\d+)(?:_|$)', scene)
			if region_match:
			    region_id = f"R{region_match.group(1)}"
			else:
			    region_id = "Rx" # For some reason there was an image that didn't have any region token, so I put this in as a contingency 
			acquisition_records.loc[mask, 'region'] = region_id
			acquisition_records.loc[mask, 'cycle'] = int(re.sub("_", "", re.search("_0\\d{2}_", scene).group()))/2 

		# Write your channel metadata (excitation/emission wavelengths; can probably eliminate later)
		channel_metadata = []
		for channel_index, channel_name in enumerate(channel_list):
			mask = ((acquisition_records["acquisition_id"] == scene_num)
				& (acquisition_records["channel_index"] == channel_index))

			channel = {"Name": channel_name }
			if mask.any(): # This whole section could probably be eliminated later; I never use this information 
				row = acquisition_records.loc[mask].iloc[0]

				if pd.notna(row.get("excitation_wavelength_nm")):
					channel["ExcitationWavelength"] = float(row["excitation_wavelength_nm"])
				if pd.notna(row.get("emission_wavelength_nm")):
					channel["EmissionWavelength"] = float(row["emission_wavelength_nm"])
			channel_metadata.append(channel)

		# Identify the exposure time in seconds
		exposure_times = []
		for channel_index in range(len(channel_list)):
			mask = ((acquisition_records["acquisition_id"] == scene_num)
				& (acquisition_records["channel_index"] == channel_index))

			if mask.any():
				row = acquisition_records.loc[mask].iloc[0]
				exposure = row.get("exposure_s")
				if pd.notna(exposure):
					exposure_times.append(float(exposure))
				else:
					exposure_times.append(0.0)
			else:
				exposure_times.append(0.0)

		# OME MapAnnotation is used to write this because Leica has unique metadata channel attributes; all of this data is then written to the individual OME-TIFF's metadata 
		map_annotation = {"Namespace": "LeicaAcquisition"}
		for channel_index, channel_name in enumerate(channel_list):
			mask = ((acquisition_records["acquisition_id"] == scene_num)
				& (acquisition_records["channel_index"] == channel_index))

			if not mask.any():
				continue
			row = acquisition_records.loc[mask].iloc[0]

			prefix = f"Channel_{channel_index}"
			map_annotation[f"{prefix}_Name"] = str(channel_name)

			# Laser wavelength
			if pd.notna(row.get("laser_wavelength_nm")):
				map_annotation[f"{prefix}_LaserWavelength_nm"] = str(row["laser_wavelength_nm"])

			# Laser intensity
			if pd.notna(row.get("laser_intensity_pct")):
				map_annotation[f"{prefix}_LaserIntensity_pct"] = str(row["laser_intensity_pct"])

			# Exposure
			if pd.notna(row.get("exposure_s")):
				map_annotation[f"{prefix}_Exposure_s"] = str(row["exposure_s"])

			# Gain
			if pd.notna(row.get("gain")):
				map_annotation[f"{prefix}_Gain"] = str(row["gain"])

			# EM gain
			if pd.notna(row.get("em_gain")):
				map_annotation[f"{prefix}_EMGain"] = str(row["em_gain"])

			# Camera
			if pd.notna(row.get("camera")):
				map_annotation[f"{prefix}_Camera"] = str(row["camera"])

			# Fluorochrome
			if pd.notna(row.get("fluorochrome")):
				map_annotation[f"{prefix}_Fluorochrome"] = str(row["fluorochrome"])

		map_annotation["Scene"] = str(scene)
		map_annotation["AcquisitionID"] = str(scene_num)

		metadata = {
			"unit": "um", # our dimensions are in microns
			"axes": "TCZYX", # the order of the dimensions: time, channel, Z, Y, X
			"Channel": channel_metadata,
			"Plane": {
				"ExposureTime": exposure_times,
				"ExposureTimeUnit": ["s"] * len(exposure_times)
			},
			"MapAnnotation": map_annotation,
			"PhysicalSizeX": img.physical_pixel_sizes.X,
			"PhysicalSizeXUnit": "µm",
			"PhysicalSizeY": img.physical_pixel_sizes.Y,
			"PhysicalSizeYUnit": "µm"
		}

		options = dict(
			photometric="minisblack",
			tile=(128, 128))

		pyramid_levels = determine_pyramid_levels(data_arr)

		print(f"	  Using {pyramid_levels} pyramid levels.")
		tif_file = os.path.join(os.path.dirname(lif_file), scene + ".ome.tiff")
		print(f'Writing .lif file as {os.path.basename(tif_file)} with dimensions {data_arr.shape} and channels {channel_list} using tifffile')

		# Actually write the file using bigtiff (since they'll be over 4GB)
		with tifffile.TiffWriter(tif_file, bigtiff=True,ome=True) as tif:
			# Full resolution
			tif.write(
				data_arr,
				subifds=pyramid_levels,
				resolution=(
					1e4 / img.physical_pixel_sizes.Y,
					1e4 / img.physical_pixel_sizes.X
				),
				metadata=metadata,
				**options)

			# Pyramid levels
			for level in range(pyramid_levels):
				mag = 2 ** (level + 1)

				print(f"	   Writing pyramid level {level}")
				tif.write(
					data_arr[..., ::mag, ::mag],
					subfiletype=1,
					resolution=(
						1e4 / mag / img.physical_pixel_sizes.Y,
						1e4 / mag / img.physical_pixel_sizes.X
					),
					**options)
		print(f"	Finished: {os.path.basename(tif_file)}")

	# Save the acquisition metadata as a CSV 
	acquisition_df = pd.DataFrame(acquisition_records)
	metadata_file = (os.path.splitext(lif_file)[0]+ "_acquisition_metadata.csv")
	acquisition_df.to_csv(metadata_file,index=False)
	print(f"\nSaved acquisition metadata: {metadata_file}")

	return acquisition_df

def main():
  parser = argparse.ArgumentParser()
  parser.add_argument("image_list", nargs="+", help="Input .lif files")
  parser.add_argument('--metadata_only', action="store_true")

  args = parser.parse_args()

  for file in args.image_list:
    lif_to_tif(lif_file=file, write_tiff=not args.metadata_only)
  
if __name__ == "__main__":
	main()
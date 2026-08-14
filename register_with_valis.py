import os
import psutil
import threading
import time
import sys
import json
import datetime
import logging
import traceback
import tifffile

os.environ["JAVA_TOOL_OPTIONS"] = (
    "-Xmx48g "
    "-Djava.awt.headless=true "
    "-Dsun.java2d.metal=false "
)

import valis
from valis import registration
from valis import valtils 
import argparse 

def log_resources(process, resource_log, interval=60):
        with open(resource_log, "w") as f:
            f.write("time_sec,cpu_percent,rss_gb,vms_gb\n")
            start = time.time()
            while True:
                io = process.io_counters()
                rss = process.memory_info().rss / 1024**3
                vms = process.memory_info().vms / 1024**3
                cpu = process.cpu_percent(interval=1)
                io_read_bytes = io.read_bytes/1024**3
                io_write_bytes = io.write_bytes/1024**3
                elapsed = time.time() - start
                f.write(f"{elapsed:.0f},{cpu:.1f},{rss:.2f},{vms:.2f}, {io_read_bytes:.2f}, {io_write_bytes:.2f}\n")
                f.flush()
                time.sleep(max(0, interval - 1))

def setup_logging(result_path, input_path=None, log_name="valis_registration", verbose=False):
    """
    Initialize logging for Jupyter or Quest:
      - Console shows only high-level INFO/WARNING/ERROR
      - Log file captures everything (DEBUG and above)
      - Log filename includes input identifier (animal/tissue/section)
    """
    import logging, os, sys, datetime, re

    os.makedirs(result_path, exist_ok=True)

    # --- Derive identifier from input path ---
    if input_path is not None:
        # Use basename without extension, e.g. RVM_20250916_O5D369_AColon19_Section2
        base_name = os.path.basename(os.path.normpath(input_path))
        # Remove known suffixes like .tif/.ome.tif/.lif
        base_name = re.sub(r"\.ome\.tif(f)?|\.tif(f)?|\.lif$", "", base_name, flags=re.IGNORECASE)
        # Simplify to avoid spaces or weird characters
        base_name = re.sub(r"[^A-Za-z0-9_\-]+", "_", base_name)
    else:
        base_name = "unknown"

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(result_path, f"{log_name}_{base_name}_{timestamp}.log")


    # --- Base logger ---
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)

    if logger.hasHandlers():
        logger.handlers.clear()

    # --- File handler (everything) ---
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    file_handler.setFormatter(file_formatter)

    # --- Console handler (high-level only) ---
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(logging.INFO if not verbose else logging.DEBUG)
    console_formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    stream_handler.setFormatter(console_formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)

    # 🔇 Silence noisy submodules *for console*, not for file
    noisy_modules = ["pyvips", "PIL", "tifffile", "matplotlib", "valis", "openslide"]
    for mod in noisy_modules:
        logging.getLogger(mod).setLevel(logging.WARNING)

    logging.info(f"📝 Logging initialized → {log_file}")
    if not verbose:
        logging.info("ℹ️ Console output limited to INFO/WARNING/ERROR; full details in log file.")

    return log_file



def register_with_valis(input_dir, result_path, output_filename, mem_gb=48, micro_reg=0.125):
    """
    Perform rigid-only registration of OME-TIFF files in Jupyter.
    - input_dir: directory with OME-TIFF images
    - result_path: output directory
    - output_filename: merged output OME-TIFF name
    - mem_gb: JVM memory (default 48 GB)
    """
    os.makedirs(result_path, exist_ok=True)
    
    valtils.DEFAULT_DAPI_NAMES=["DAPI"]
    
    try:
        logging.info("Initializing VALIS registration pipeline...")
        reg = registration.Valis(
            input_dir,
            result_path,
            norm_method=None,
            non_rigid_registrar_cls=None,
            micro_rigid_registrar_cls=valis.micro_rigid_registrar.MicroRigidRegistrar,
            micro_rigid_registrar_params={"scale": micro_reg, "roi": valis.micro_rigid_registrar.ROI_MATCHES}
        )
        #assert any("DAPI" in c for c in reg.channel_names), "DAPI channel not found!"
        reg.reference_img_fiducial_channel = 3
        reg.non_reference_img_fiducial_channel = 3

        if not hasattr(reg, "non_rigid_reg_kwargs"):
            reg.non_rigid_reg_kwargs = {}

        logging.info("Performing rigid registration (non-rigid disabled)...")
        rigid_reg = reg.register()
        logging.info("Rigid registration complete.")
        
        print("Using fiducial channel:", reg.reference_img_fiducial_channel)

        output_fullpath = os.path.join(result_path, output_filename)
        logging.info(f"Merging registered slides: {output_fullpath}")
        
        merged_img, channel_names, ome_xml = reg.warp_and_merge_slides(
            dst_f=output_fullpath,
            drop_duplicates=False,
            crop="overlap"
        )
        logging.info("Merge completed successfully.")

        # Save metadata matching output file name
        base_name = os.path.splitext(output_filename)[0]
        metadata_json = os.path.join(result_path, f"{base_name}_metadata.json")
        merged_metadata = {
            "input_dir": input_dir,
            "result_path": result_path,
            "merged_output": os.path.basename(output_fullpath),
            "channel_names": channel_names or [],
            "input_files": reg.original_img_list,
            "micro_reg_scale":micro_reg            
        }

        with open(metadata_json, "w") as f:
            json.dump(merged_metadata, f, indent=2)
        logging.info(f"Metadata saved: {metadata_json}")

        logging.info("VALIS registration pipeline complete.")
        
        return merged_img, channel_names, ome_xml

    except Exception as e:
        logging.exception("VALIS registration failed:")
        raise e

def main():
    parser = argparse.ArgumentParser(
        description="Register and merge a directory of OME-TIFF images using VALIS."
    )
    parser.add_argument("input_dir", help="Directory containing OME-TIFF files to register")
    parser.add_argument("result_path", help="Directory for VALIS results and logs")
    parser.add_argument("output_filename", help="Filename for merged registered image (e.g. merged_output.ome.tif)")
    parser.add_argument("--mem_gb", type=int, default=48, help="Memory to allocate to JVM (default=48GB)")
    parser.add_argument("--micro_reg", type=float, default=0.125, help="Scale for the micro-registration (default=0.125). Higher numbers increase precision, but take longer.")
    parser.add_argument("--verbose_logging", default=False)
    args = parser.parse_args()

    log_file = setup_logging(args.result_path, verbose=args.verbose_logging)
    logging.info(f"Initializing JVM with {args.mem_gb} GB heap space...")
    registration.init_jvm(mem_gb=args.mem_gb)
    logging.info("JVM initialized successfully.")
    resource_log = os.path.join(args.result_path, "resource_usage.log")
    
    process = psutil.Process(os.getpid())
    
    threading.Thread(target=log_resources, args=(process, resource_log), daemon=True).start()

    try:
        register_with_valis(
            input_dir=args.input_dir,
            result_path=args.result_path,
            output_filename=args.output_filename,
        )
    finally:
        registration.kill_jvm()
        logging.info("JVM terminated and script complete.")
        logging.info(f"Full log saved to: {log_file}")


if __name__ == "__main__":
    main()

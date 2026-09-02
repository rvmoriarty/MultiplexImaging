#!/bin/bash
#SBATCH --account=pXXXX  ## YOUR ACCOUNT pXXXX or bXXXX
#SBATCH --partition=normal ### PARTITION (buyin, short, normal, etc)
#SBATCH --nodes=1 ## how many computers do you need
#SBATCH --ntasks-per-node=1 ## how many cpus or processors do you need on each computer
#SBATCH --cpus-per-task=12
#SBATCH --time=4:00:00 ## how long does this need to run (remember different partitions have restrictions on this param)
#SBATCH --mem=48GB ## how much RAM do you need per node/computer (this effects your FairShare score so be careful to not ask for more than you need))
#SBATCH --job-name=JOB_NAME  ## When you run squeue -u NETID this is how you can identify the job
#SBATCH --output=%x_lif_conversion_%j.out ## standard out and standard error goes to this file
#SBATCH --mail-type=ALL ## you can receive e-mail alerts from SLURM when your job begins and when your job finishes (completed, failed, etc)
#SBATCH --mail-user=ryan.moriarty@northwestern.edu ## your email

module purge all
eval "$(conda shell.bash hook)"
conda activate /your/environment/.conda/envs/lif_conversion 

export CONDA_PREFIX=/your/environment/.conda/envs/lif_conversion 
cd /your/directory/with/lif/files

python /path/to/lif_to_tif.py /path/to/your/*Merged.lif 

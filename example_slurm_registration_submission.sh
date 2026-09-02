#!/bin/bash
#SBATCH --account=ACCT  ## YOUR ACCOUNT pXXXX or bXXXX
#SBATCH --partition=normal ### PARTITION (buyin, short, normal, etc)
#SBATCH --nodes=1 ## how many computers do you need
#SBATCH --ntasks-per-node=1 ## how many cpus or processors do you need on each computer
#SBATCH --cpus-per-task=12 
#SBATCH --time=24:00:00 ## how long does this need to run (remember different partitions have restrictions on this param)
#SBATCH --mem=64GB ## how much RAM do you need per node/computer (this effects your FairShare score so be careful to not ask for more than you need))
#SBATCH --job-name=NAME ## When you run squeue -u NETID this is how you can identify the job
#SBATCH --output=%x_valis_%j.out ## standard out and standard error goes to this file; "%x" indicates to use the job name in the output file, "%j" is the job ID assigned
#SBATCH --mail-type=ALL ## you can receive e-mail alerts from SLURM when your job begins and when your job finishes (completed, failed, etc)
#SBATCH --mail-user=ryan.moriarty@northwestern.edu ## your email

module purge all
eval "$(conda shell.bash hook)"
conda activate your/conda/environment/.conda/envs/valis_registration

export CONDA_PREFIX=your/conda/environment/.conda/envs/valis_registration
export LD_LIBRARY_PATH=$CONDA_PREFIX/lib:$LD_LIBRARY_PATH 

cd /directory/with/files 

python register_with_valis.py \
    /path/to/ome-tiff/folder \
    path/to/results/directory \
    output_registered.ome.tiff

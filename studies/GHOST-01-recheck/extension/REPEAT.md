# Sensitivity check · post hoc

The first extension run reported 17/20 full-conversion time wins >=20% on the new releases. To check timing sensitivity, run the same script twice more in fresh CPython processes, changing only the order seed to 740422 and 740423. The fixture seed stays fixed. Use the same cached bytes as inputs. Retain all runs. Compare the range of the three group medians, the counts per run and the intersection of >=20% winners. The first run remains the primary descriptive run. Do not count the two repeats as additional releases, hardware or independent replications.

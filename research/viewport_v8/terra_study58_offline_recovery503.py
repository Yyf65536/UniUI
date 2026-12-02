"""Local continuation adapter; original frozen offline method unchanged."""
from . import terra_study58_offline_v2 as offline
from .terra_study58_recovery503 import N, verify
offline.N=N
offline.verify=verify
if __name__=='__main__':offline.run()

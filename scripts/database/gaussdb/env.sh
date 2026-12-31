# Source from the repository root before starting Python on Linux.
gauss_lib_dir=$("$1" -c '
from personainsight.repositories.db_driver import gaussdb_lib_dir
print(gaussdb_lib_dir() or "")
')
if [[ -n $gauss_lib_dir ]]; then
  if [[ ! -d $gauss_lib_dir || $gauss_lib_dir == *:* || $gauss_lib_dir == *";"* ]]; then
    echo "MEM0_GAUSSDB_LIB_DIR 必须指向单个有效目录" >&2
    exit 1
  fi
  if [[ -f $gauss_lib_dir/.persona-gaussdb-kit && -d $gauss_lib_dir/adapter ]]; then
    export PYTHONPATH="$gauss_lib_dir/adapter${PYTHONPATH:+:$PYTHONPATH}"
  fi
  if [[ ${LD_LIBRARY_PATH:-} != "$gauss_lib_dir" && ${LD_LIBRARY_PATH:-} != "$gauss_lib_dir":* ]]; then
    export LD_LIBRARY_PATH="$gauss_lib_dir${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  fi
fi

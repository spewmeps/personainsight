# Called from the project root. Only the allowlisted launcher values are exported.
load_launch_env() {
  local values key value
  values=$(.venv/bin/python -m backend.common.launch "$1") || return 1
  while IFS='=' read -r key value; do
    export "$key=$value"
  done <<< "$values"
}

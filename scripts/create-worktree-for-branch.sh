#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: scripts/create-worktree-for-branch.sh <branch> [--from <start-point>]

Create or locate a Git worktree for <branch>.
Prints the resolved absolute worktree path to stdout on success.
All progress and diagnostics are written to stderr.
EOF
}

branch=""
from_ref=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --from)
      if [ "$#" -lt 2 ] || [ -z "${2:-}" ]; then
        printf 'Error: --from requires a start-point argument\n' >&2
        exit 2
      fi
      if [ -n "$from_ref" ]; then
        printf 'Error: duplicate --from option\n' >&2
        exit 2
      fi
      from_ref="$2"
      shift 2
      ;;
    --from=*)
      val="${1#--from=}"
      if [ -z "$val" ]; then
        printf 'Error: --from requires a start-point argument\n' >&2
        exit 2
      fi
      if [ -n "$from_ref" ]; then
        printf 'Error: duplicate --from option\n' >&2
        exit 2
      fi
      from_ref="$val"
      shift
      ;;
    --)
      shift
      if [ "$#" -gt 0 ] && [ -z "$branch" ]; then
        branch="$1"
        shift
      fi
      if [ "$#" -gt 0 ]; then
        printf 'Error: unexpected extra argument: %s\n' "$1" >&2
        exit 2
      fi
      ;;
    -*)
      printf 'Error: unknown option: %s\n' "$1" >&2
      usage
      exit 2
      ;;
    *)
      if [ -n "$branch" ]; then
        printf 'Error: unexpected extra argument: %s\n' "$1" >&2
        exit 2
      fi
      branch="$1"
      shift
      ;;
  esac
done

if [ -z "$branch" ]; then
  printf 'Error: branch name is required\n' >&2
  usage
  exit 2
fi

if ! checked="$(git check-ref-format --branch "$branch" 2>/dev/null)" || [ "$checked" != "$branch" ]; then
  printf 'Error: invalid branch name: %s\n' "$branch" >&2
  exit 2
fi

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'Error: not inside a Git worktree\n' >&2
  exit 1
fi

# The invoking worktree (not the main worktree) is the fixed source for environment inheritance
src_root="$(git rev-parse --show-toplevel)"
src_root="$(cd -P "$src_root" && pwd -P)"

full_ref="refs/heads/$branch"

# 1. Inspect registered Git worktrees (porcelain -z handles spaces safely)
main_root=""
wt_paths=()
wt_branches=()
cur_path=""
cur_branch=""

while IFS= read -r -d '' line; do
  if [ -z "$line" ]; then
    if [ -n "$cur_path" ]; then
      wt_paths+=("$cur_path")
      wt_branches+=("$cur_branch")
      if [ -z "$main_root" ]; then
        main_root="$cur_path"
      fi
    fi
    cur_path=""
    cur_branch=""
    continue
  fi
  case "$line" in
    worktree\ *)
      cur_path="${line#worktree }"
      ;;
    branch\ *)
      cur_branch="${line#branch }"
      ;;
  esac
done < <(git worktree list --porcelain -z)

if [ -n "$cur_path" ]; then
  wt_paths+=("$cur_path")
  wt_branches+=("$cur_branch")
  if [ -z "$main_root" ]; then
    main_root="$cur_path"
  fi
fi

# If branch is already checked out in main or any linked worktree, return its resolved path immediately
for i in "${!wt_paths[@]}"; do
  if [ "${wt_branches[$i]}" = "$full_ref" ]; then
    existing="${wt_paths[$i]}"
    if [ -d "$existing" ]; then
      existing="$(cd -P "$existing" && pwd -P)"
    fi
    printf '%s\n' "$existing"
    exit 0
  fi
done

if [ -z "$main_root" ]; then
  main_root="$(git rev-parse --show-toplevel)"
fi
main_root="$(cd -P "$main_root" && pwd -P)"

# 2. Read repository-local worktree settings
wt_mode="$(git config --local --get iaw.worktree.mode 2>/dev/null || true)"
wt_dir="$(git config --local --get iaw.worktree.dir 2>/dev/null || true)"
has_dev_role=0
dev_role=""
if dev_role="$(git config --local --get iaw.branch.develop 2>/dev/null)"; then
  has_dev_role=1
fi
has_main_role=0
main_role=""
if main_role="$(git config --local --get iaw.branch.main 2>/dev/null)"; then
  has_main_role=1
fi

if [ -z "$wt_dir" ]; then
  wt_dir=".worktree"
fi

if [ "$wt_mode" = "external" ] || [[ "$wt_dir" = /* ]]; then
  base_dir="$wt_dir"
else
  base_dir="$main_root/$wt_dir"
fi

# Validate base_dir is not a symlink or non-directory
if [ -L "$base_dir" ]; then
  printf 'Error: worktree base directory cannot be a symlink: %s\n' "$base_dir" >&2
  exit 1
fi
if [ -e "$base_dir" ] && [ ! -d "$base_dir" ]; then
  printf 'Error: worktree base path is not a directory: %s\n' "$base_dir" >&2
  exit 1
fi

# Resolve base_dir physical path if it exists, or nearest existing ancestor
resolve_physical_parent() {
  local p="$1"
  local rel=""
  while [ ! -e "$p" ] && [ ! -L "$p" ]; do
    local base
    base="$(basename "$p")"
    if [ -z "$rel" ]; then
      rel="$base"
    else
      rel="$base/$rel"
    fi
    local parent
    parent="$(dirname "$p")"
    if [ "$parent" = "$p" ]; then
      break
    fi
    p="$parent"
  done
  if [ -L "$p" ]; then
    printf 'Error: path segment is a symlink: %s\n' "$p" >&2
    return 1
  fi
  local real_p
  real_p="$(cd -P "$p" && pwd -P)"
  if [ -n "$rel" ]; then
    printf '%s/%s' "$real_p" "$rel"
  else
    printf '%s' "$real_p"
  fi
}

real_base="$(resolve_physical_parent "$base_dir")"

# Walk branch segments to guard against symlinks and path escape
IFS='/' read -r -a branch_parts <<< "$branch"
cur_check="$real_base"
for part in "${branch_parts[@]}"; do
  [ -z "$part" ] && continue
  cur_check="$cur_check/$part"
  if [ -L "$cur_check" ]; then
    printf 'Error: target path contains a symlink: %s\n' "$cur_check" >&2
    exit 1
  fi
done

target_dir="$cur_check"

# Check target occupation by any registered worktree
for wt in "${wt_paths[@]}"; do
  wt_real="$wt"
  if [ -d "$wt" ]; then
    wt_real="$(cd -P "$wt" && pwd -P)"
  fi
  if [ "$wt_real" = "$target_dir" ]; then
    printf 'Error: target path is already registered as a worktree: %s\n' "$target_dir" >&2
    exit 1
  fi
  case "$wt_real" in
    "$target_dir"/*)
      printf 'Error: target path contains another registered worktree: %s\n' "$wt_real" >&2
      exit 1
      ;;
  esac
  case "$target_dir" in
    "$wt_real"/*)
      # Allow internal base_dir living inside main_root, forbid nesting inside other worktrees
      case "$real_base" in
        "$wt_real"/*) ;;
        *)
          printf 'Error: target path is inside another registered worktree: %s\n' "$wt_real" >&2
          exit 1
          ;;
      esac
      ;;
  esac
done

# Check target directory state (absent or unregistered empty directory allowed)
if [ -e "$target_dir" ] || [ -L "$target_dir" ]; then
  if [ -L "$target_dir" ] || [ ! -d "$target_dir" ]; then
    printf 'Error: target path exists and is not a directory: %s\n' "$target_dir" >&2
    exit 1
  fi
  if [ -n "$(ls -A "$target_dir")" ]; then
    printf 'Error: target directory is not empty: %s\n' "$target_dir" >&2
    exit 1
  fi
fi

# 3. Dispatch: existing local branch vs new branch
if git show-ref --verify --quiet "$full_ref"; then
  mkdir -p "$(dirname "$target_dir")"
  git worktree add -- "$target_dir" "$branch" >&2
else
  start_commit=""
  if [ -n "$from_ref" ]; then
    if ! start_commit="$(git rev-parse --verify --quiet "${from_ref}^{commit}" 2>/dev/null)"; then
      printf 'Error: invalid start-point specified with --from: %s\n' "$from_ref" >&2
      exit 1
    fi
  elif [ "$has_dev_role" -eq 1 ] || [ "$has_main_role" -eq 1 ]; then
    if [ -n "$dev_role" ] && start_commit="$(git rev-parse --verify --quiet "refs/heads/${dev_role}^{commit}" 2>/dev/null)"; then
      :
    elif [ -n "$main_role" ] && start_commit="$(git rev-parse --verify --quiet "refs/heads/${main_role}^{commit}" 2>/dev/null)"; then
      :
    else
      printf 'Error: no available develop or main branch start-point; specify one explicitly with --from <ref>\n' >&2
      exit 1
    fi
  else
    if ! start_commit="$(git rev-parse --verify --quiet "HEAD^{commit}" 2>/dev/null)"; then
      printf 'Error: current HEAD has no valid commit; specify a start-point explicitly with --from <ref>\n' >&2
      exit 1
    fi
  fi
  mkdir -p "$(dirname "$target_dir")"
  git worktree add -b "$branch" -- "$target_dir" "$start_commit" >&2
fi

actual_path="$(cd -P "$target_dir" && pwd -P)"

# 3b. Inherit environment from the invoking worktree (only on newly registered worktrees)
inherited=()

inherit_fail() {
  printf 'Error: environment inheritance failed: %s\n' "$1" >&2
  printf 'Worktree preserved at: %s\n' "$actual_path" >&2
  if [ "${#inherited[@]}" -gt 0 ]; then
    printf 'Completed: %s\n' "${inherited[*]}" >&2
  else
    printf 'Completed: (none)\n' >&2
  fi
  printf 'Next: remove or fix the reported path manually, then copy the missing items from %s; the init script was not run.\n' "$src_root" >&2
  exit 1
}

# Every existing component of a target-relative directory must be a real directory (never a link)
guard_dir() {
  local rel="$1" cur="$actual_path" part
  local IFS=/
  for part in $rel; do
    cur="$cur/$part"
    if [ -L "$cur" ]; then
      inherit_fail "target path is a symlink: $cur"
    fi
    if [ -e "$cur" ] && [ ! -d "$cur" ]; then
      inherit_fail "target path is not a directory: $cur"
    fi
  done
}

copy_entry() {
  local s="$1" d="$2" listing="$3" link l rel parent
  if [ -L "$s" ]; then
    link="$(readlink "$s")" || return 1
    [[ "$link" = /* ]] || link="${s%/*}/$link"
    ln -s -- "$link" "$d"
    return
  fi

  # This function is called under ||, so errexit alone cannot propagate errors.
  cp -RPp "$s" "$d" || return 1
  find "$d" -type l -print0 > "$listing" || return 1
  while IFS= read -r -d '' l; do
    link="$(readlink "$l")" || return 1
    [[ "$link" = /* ]] && continue
    rel="${l#"$d"/}"
    parent="$s"
    [[ "$rel" != */* ]] || parent="$s/${rel%/*}"
    rm -f -- "$l" || return 1
    ln -s -- "$parent/$link" "$l" || return 1
  done < "$listing"
}

inherit_environment() {
  local config=.codex/config.toml root entry target rel tracked listing
  local pending=()
  if [ ! -L "$src_root/.codex" ] && [ -f "$src_root/$config" ] && [ ! -L "$src_root/$config" ]; then
    guard_dir .codex
    target="$actual_path/$config"
    if [ -L "$target" ] || { [ -e "$target" ] && [ ! -f "$target" ]; }; then
      inherit_fail "target config is not a regular file: $target"
    fi
    pending+=("$config")
  fi

  # Collect all candidates before writing. An index error must never mean "untracked".
  for root in .agents/skills .claude/skills; do
    [ ! -L "$src_root/${root%/*}" ] && [ ! -L "$src_root/$root" ] && [ -d "$src_root/$root" ] || continue
    guard_dir "$root"
    [ -r "$src_root/$root" ] && [ -x "$src_root/$root" ] || inherit_fail "cannot list $root"
    for entry in "$src_root/$root"/* "$src_root/$root"/.[!.]* "$src_root/$root"/..?*; do
      [ -L "$entry" ] || [ -d "$entry" ] || continue
      rel="$root/${entry##*/}"
      target="$actual_path/$rel"
      [ ! -L "$target" ] && [ ! -e "$target" ] || continue
      tracked="$(git -C "$src_root" --literal-pathspecs ls-files --cached -- "$rel")" ||
        inherit_fail "cannot inspect source index for $rel"
      [ -z "$tracked" ] || continue
      pending+=("$rel")
    done
  done

  [ "${#pending[@]}" -gt 0 ] || return 0
  listing="$(mktemp)" || inherit_fail "cannot prepare temporary link list"
  trap 'rm -f -- "$listing"' EXIT
  for rel in "${pending[@]}"; do
    target="$actual_path/$rel"
    guard_dir "${rel%/*}"
    mkdir -p "${target%/*}" || inherit_fail "cannot create ${target%/*}"
    if [ "$rel" = "$config" ]; then
      [ ! -L "$target" ] || inherit_fail "target config is a symlink: $target"
      cp -f "$src_root/$rel" "$target" || inherit_fail "cannot copy $rel"
    else
      [ ! -L "$target" ] && [ ! -e "$target" ] || inherit_fail "target changed: $target"
      copy_entry "$src_root/$rel" "$target" "$listing" || inherit_fail "cannot copy $rel"
    fi
    inherited+=("$rel")
    printf 'Inherited: %s\n' "$rel" >&2
  done
  rm -f -- "$listing"
  trap - EXIT
}

inherit_environment

# 4. Run authorized worktree init script once on newly registered worktree
init_path="$(git config --local --get iaw.worktree.init.path 2>/dev/null || true)"
init_sha="$(git config --local --get iaw.worktree.init.sha256 2>/dev/null || true)"

if [ -n "$init_path" ]; then
  if [[ "$init_path" = /* ]]; then
    resolved_init="$init_path"
  else
    resolved_init="$main_root/${init_path#./}"
  fi

  if [ -L "$resolved_init" ] || [ ! -f "$resolved_init" ] || [ ! -r "$resolved_init" ]; then
    printf 'Error: worktree init script is missing, unreadable, or a symlink: %s\n' "$resolved_init" >&2
    printf 'Worktree preserved at: %s\n' "$actual_path" >&2
    printf 'Next: inspect %s and re-authorize a valid init script.\n' "$actual_path" >&2
    exit 1
  fi

  init_dir_real="$(cd -P "$(dirname "$resolved_init")" && pwd -P)"
  resolved_init_real="$init_dir_real/$(basename "$resolved_init")"
  if [ "$resolved_init_real" != "$resolved_init" ]; then
    printf 'Error: worktree init script resolved path changed: expected %s, got %s\n' "$resolved_init" "$resolved_init_real" >&2
    printf 'Worktree preserved at: %s\n' "$actual_path" >&2
    printf 'Next: re-preview and re-authorize the init script path and SHA-256.\n' >&2
    exit 1
  fi

  if command -v shasum >/dev/null 2>&1; then
    digest_command=(shasum -a 256)
  elif command -v sha256sum >/dev/null 2>&1; then
    digest_command=(sha256sum)
  else
    printf 'Error: neither shasum nor sha256sum is available to verify worktree init script\n' >&2
    printf 'Worktree preserved at: %s\n' "$actual_path" >&2
    exit 1
  fi

  script_digest() {
    "${digest_command[@]}" < "$1" | awk '{print tolower($1)}'
  }
  actual_sha="$(script_digest "$resolved_init_real")"
  expected_sha="$(printf '%s' "$init_sha" | tr 'A-F' 'a-f')"
  approved=0
  if [ -n "$expected_sha" ] && [ "$actual_sha" = "$expected_sha" ]; then
    approved=1
  elif [ -t 0 ] && [ -t 2 ]; then
    shown_identity="$(ls -di "$resolved_init_real")"
    printf 'Worktree init script requires confirmation:\n' >&2
    printf '  Path: %s\n' "$resolved_init_real" >&2
    printf '  SHA-256: %s\n' "$actual_sha" >&2
    if [ -n "$expected_sha" ]; then
      printf '  Previously approved SHA-256: %s (mismatch)\n' "$expected_sha" >&2
    else
      printf '  Previously approved SHA-256: (none)\n' >&2
    fi
    printf -- '--- Begin Script Content ---\n' >&2
    cat "$resolved_init_real" >&2
    printf -- '\n--- End Script Content ---\n' >&2
    printf 'Run this init script in %s? [y/N] ' "$actual_path" >&2
    answer=""
    read -r answer || true
    if [ "$answer" = "y" ] || [ "$answer" = "Y" ]; then
      # Re-verify the same resolved path and bytes that were shown before running anything
      if [ "$(git config --local --get iaw.worktree.init.path)" != "$init_path" ] ||
         [ -L "$resolved_init" ] || [ ! -f "$resolved_init" ] || [ ! -r "$resolved_init" ] ||
         [ "$(ls -di "$resolved_init")" != "$shown_identity" ]; then
        printf 'Error: worktree init script path changed during confirmation: %s\n' "$resolved_init" >&2
      else
        again_dir_real="$(cd -P "$(dirname "$resolved_init")" && pwd -P)"
        again_real="$again_dir_real/$(basename "$resolved_init")"
        if [ "$again_real" != "$resolved_init_real" ]; then
          printf 'Error: worktree init script resolved path changed during confirmation: expected %s, got %s\n' "$resolved_init_real" "$again_real" >&2
        else
          again_sha="$(script_digest "$again_real")"
          if [ "$again_sha" = "$actual_sha" ]; then
            approved=1
          else
            printf 'Error: worktree init script content changed during confirmation\n' >&2
          fi
        fi
      fi
    fi
  fi

  if [ "$approved" -ne 1 ]; then
    if [ -z "$expected_sha" ]; then
      printf 'Error: worktree init script is not authorized (missing SHA-256 approval) for %s (actual SHA-256: %s)\n' "$resolved_init_real" "$actual_sha" >&2
    else
      printf 'Error: worktree init script SHA-256 mismatch for %s (expected %s, actual %s)\n' "$resolved_init_real" "$expected_sha" "$actual_sha" >&2
    fi
    printf 'Worktree preserved at: %s\n' "$actual_path" >&2
    printf 'Next: inspect %s, preview with --dry-run --worktree --worktree-init %s, and authorize with --approve-worktree-init %s\n' "$actual_path" "$resolved_init_real" "$actual_sha" >&2
    exit 1
  fi

  init_rc=0
  if [ -x "$resolved_init_real" ]; then
    (cd "$actual_path" && "$resolved_init_real") >&2 || init_rc=$?
  else
    (cd "$actual_path" && sh "$resolved_init_real") >&2 || init_rc=$?
  fi

  if [ "$init_rc" -ne 0 ]; then
    git config --local --unset iaw.worktree.init.sha256 >/dev/null 2>&1 || true
    printf 'Error: worktree init script failed with exit code %s: %s\n' "$init_rc" "$resolved_init_real" >&2
    printf 'Worktree preserved at: %s\n' "$actual_path" >&2
    printf 'Authorization invalidated. Re-running will not automatically retry.\n' >&2
    printf 'Next: cd %s to inspect and fix manually, then re-preview and re-authorize if needed.\n' "$actual_path" >&2
    exit "$init_rc"
  fi
fi

printf '%s\n' "$actual_path"

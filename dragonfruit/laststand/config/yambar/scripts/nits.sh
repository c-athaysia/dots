NITS_MAX=1000
STEP=5
PIDF=${XDG_RUNTIME_DIR:-/tmp}/yambar-nits.pid

DDC="flock ${XDG_RUNTIME_DIR:-/tmp}/ddc.lock ddcutil --noverify --sleep-multiplier .3"

refresh() { [ -s "$PIDF" ] && kill -USR1 "$(cat "$PIDF")" 2>/dev/null; true; }

nits() {
	# --terse: "VCP 10 C <current> <max>"
	set -- $($DDC --terse getvcp 10 2>/dev/null)
	if [ "$1" = VCP ] && [ "${5:-0}" -gt 0 ]; then
		echo $(( $4 * NITS_MAX / $5 ))
	else
		echo --
	fi
}

case "$1" in
up)   $DDC setvcp 10 + "$STEP"; refresh ;;
down) $DDC setvcp 10 - "$STEP"; refresh ;;
watch)
	echo $$ > "$PIDF"
	trap : USR1
	while :; do
		if command -v ddcutil >/dev/null 2>&1; then n=$(nits); else n=--; fi
		printf 'nit|string|%s\n\n' "$n"
		sleep 60 & wait $!
		kill $! 2>/dev/null
	done ;;
refresh) refresh ;;
*) echo "usage: nits.sh watch|up|down|refresh" >&2; exit 2 ;;
esac

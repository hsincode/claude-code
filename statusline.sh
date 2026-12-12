#!/usr/bin/env bash
# Claude Code status line (settings.json statusLine.command).
#   Opus 5.5 · medium · ctx 79.9k · 8%    reset 39m · 5h 15% · 7d 15% · fable 5%
#   ~/ghq/github.com/hsincode · main                                 my-task
# Catppuccin truecolour: the flavour (latte / mocha) and the accent follow the
# current dwm theme (~/.local/state/dwm/theme, written by dwm on every switch;
# the accent comes from ~/.config/dwm/themes/<theme>.env). Without dwm, set
# CLAUDE_STATUSLINE_FLAVOUR (latte / mocha) and CLAUDE_STATUSLINE_ACCENT
# (a Catppuccin colour name); the default flavour follows the macOS appearance
# (dark → mocha, light → latte) and the accent is peach. Everything else
# comes from the JSON on stdin, except the Fable weekly limit, which is fetched
# in the background and cached (see below). On the Ultra plan
# (~/.claude.json .oauthAccount.planDisplayName) the 5-hour limit and its reset
# countdown are left out, and the countdown to the weekly reset takes their
# place (reset 3d04h · 7d 15%); other plans don't show the weekly countdown.

IFS=$'\x1f' read -r model effort tokens used h5 h5reset d7 d7reset dir sid sname < <(jq -r '[
	.model.display_name // "?",
	.effort.level // "",
	(.context_window.total_input_tokens // ""),
	(.context_window.used_percentage // ""),
	(.rate_limits.five_hour.used_percentage // ""),
	(.rate_limits.five_hour.resets_at // ""),
	(.rate_limits.seven_day.used_percentage // ""),
	(.rate_limits.seven_day.resets_at // ""),
	.workspace.current_dir // .cwd // "",
	.session_id // "",
	.session_name // ""
] | map(tostring) | join("\u001f")')

# --- palette ----------------------------------------------------------------
theme=$(cat "${XDG_STATE_HOME:-$HOME/.local/state}/dwm/theme" 2>/dev/null)
ACCENT=peach
envf=$HOME/.config/dwm/themes/$theme.env
[ -r "$envf" ] && ACCENT=$(sed -n "s/^ACCENT='\(.*\)'/\1/p" "$envf")
FLAVOUR=${CLAUDE_STATUSLINE_FLAVOUR:-${theme##*-}}
# no dwm (macOS): follow the system appearance, as Ghostty's
# "theme = dark:Catppuccin Mocha, light:Catppuccin Latte" does
if [ -z "$FLAVOUR" ] && [ "$(uname)" = Darwin ]; then
	[ "$(defaults read -g AppleInterfaceStyle 2>/dev/null)" = Dark ] && FLAVOUR=mocha || FLAVOUR=latte
fi
ACCENT=${CLAUDE_STATUSLINE_ACCENT:-$ACCENT}
declare -A C
if [ "$FLAVOUR" = latte ]; then
	C=([rosewater]=dc8a78 [flamingo]=dd7878 [pink]=ea76cb [mauve]=8839ef [red]=d20f39
	   [maroon]=e64553 [peach]=fe640b [yellow]=df8e1d [green]=40a02b [teal]=179299
	   [sky]=04a5e5 [sapphire]=209fb5 [blue]=1e66f5 [lavender]=7287fd [text]=4c4f69
	   [subtext1]=5c5f77 [subtext0]=6c6f85 [overlay2]=7c7f93 [overlay1]=8c8fa1
	   [overlay0]=9ca0b0 [surface2]=acb0be [surface0]=ccd0da [base]=eff1f5 [crust]=dce0e8)
else
	C=([rosewater]=f5e0dc [flamingo]=f2cdcd [pink]=f5c2e7 [mauve]=cba6f7 [red]=f38ba8
	   [maroon]=eba0ac [peach]=fab387 [yellow]=f9e2af [green]=a6e3a1 [teal]=94e2d5
	   [sky]=89dceb [sapphire]=74c7ec [blue]=89b4fa [lavender]=b4befe [text]=cdd6f4
	   [subtext1]=bac2de [subtext0]=a6adc8 [overlay2]=9399b2 [overlay1]=7f849c
	   [overlay0]=6c7086 [surface2]=585b70 [surface0]=313244 [base]=1e1e2e [crust]=11111b)
fi
fg() { # fg <name> [bold]: truecolour escape for a palette colour
	local h=${C[$1]:-${C[text]}}
	printf '\e[%s38;2;%d;%d;%dm' "${2:+1;}" $((16#${h:0:2})) $((16#${h:2:2})) $((16#${h:4:2}))
}
bg() { # bg <name>: truecolour background escape for a palette colour
	local h=${C[$1]:-${C[base]}}
	printf '\e[48;2;%d;%d;%dm' $((16#${h:0:2})) $((16#${h:2:2})) $((16#${h:4:2}))
}
tint() { # tint <name> <percent>: background of a palette colour laid over base
	local h=${C[$1]} b=${C[base]} p=$2 o='' i
	for i in 0 2 4; do
		o+=";$(( (16#${h:i:2} * p + 16#${b:i:2} * (100 - p) + 50) / 100 ))"
	done
	printf '\e[48;2%sm' "$o"
}
R=$'\e[0m'
TEXT=$(fg text) LBL=$(fg overlay1) SEP="$(fg surface2) · $R"

# level <percent>: green, yellow from 50 %, peach from 70 %, red from 85 %
level() {
	local p=${1%.*}
	if ((p >= 85)); then fg red bold; elif ((p >= 70)); then fg peach
	elif ((p >= 50)); then fg yellow; else fg green; fi
}
pct() { [ -n "$1" ] && printf '%s%.0f%%%s' "$(level "$1")" "$1" "$R"; }

# effort as a badge in cool colours only, deepening as it rises, so it never
# reads as one of the usage warnings (green / yellow / peach / red) and stays
# clear of the branch (mauve) and the dwm accents (peach / lavender / mauve).
# Latte's cool colours are too pale as text (contrast 2.8-3.3 on base), so
# Low-XHigh lay the colour under the text at 30 % (text contrast >= 4.5 in
# both flavours). Low-XHigh are never bold, so only the colour tells them
# apart; Max is the exception and keeps its solid bold badge. On Mocha the 30 %
# tint turns muddy, so Low-XHigh share one surface0 badge with the text in the
# colour itself, and Max takes crust text
if [ "$FLAVOUR" = latte ]; then
	case $effort in
		low) EFF=$(tint overlay2 30)$(fg text) ;; medium) EFF=$(tint teal 30)$(fg text) ;;
		high) EFF=$(tint sapphire 30)$(fg text) ;; xhigh) EFF=$(tint blue 30)$(fg text) ;;
		max) EFF=$(bg blue)$(fg base bold) ;; *) EFF=$(fg subtext1) ;;
	esac
else
	case $effort in
		low) EFF=$(bg surface0)$(fg overlay2) ;; medium) EFF=$(bg surface0)$(fg teal) ;;
		high) EFF=$(bg surface0)$(fg sapphire) ;; xhigh) EFF=$(bg surface0)$(fg blue) ;;
		max) EFF=$(bg blue)$(fg crust bold) ;; *) EFF=$(fg subtext1) ;;
	esac
fi
# shown capitalised and padded inside its badge: Low, Medium, High, XHigh, Max
case $effort in
	xhigh) effort=" XHigh " ;; low | medium | high | max) effort=" ${effort^} " ;;
	*) effort=${effort^} ;;
esac

# --- layout -----------------------------------------------------------------
# Segments are kept as (text, visible width) so the right block can be
# aligned without counting escape codes.
left= lw=0 right= rw=0
add() { # add <side> <coloured text> <plain text>
	local sep=$SEP sw=3
	if [ "$1" = l ]; then
		[ -z "$left" ] && sep= sw=0
		left+=$sep$2 lw=$((lw + sw + ${#3}))
	else
		[ -z "$right" ] && sep= sw=0
		right+=$sep$2 rw=$((rw + sw + ${#3}))
	fi
}

add l "$(fg "$ACCENT" bold)$model$R" "$model"
[ -n "$effort" ] && add l "$EFF$effort$R" "$effort"
if [ -n "$tokens" ] && [ "$tokens" != 0 ]; then
	k=$(awk -v t="$tokens" 'BEGIN { if (t >= 1000) printf "%.1fk", t / 1000; else printf "%d", t }')
	add l "${LBL}ctx$R $TEXT$k$R" "ctx $k"
	# How far to auto-compaction. Claude Code compacts at
	#   window - min(maxOutputTokens, 20000) - 13000
	# (v2.1.336: dpe / l0 / wKe), where window is the auto-compact window
	# (autoCompactWindow, or the server's "auto" value). The stdin JSON does
	# not carry that window, but used_percentage is rounded tokens/window, so
	# each refresh narrows the window to an interval; the intervals are
	# intersected per session and model in a cache, and the roundest number
	# inside is taken (windows are 200k, 400k, 500k, 1M ...).
	if [ -n "$used" ] && ((${used%.*} > 0)); then
		wcache=${XDG_CACHE_HOME:-$HOME/.cache}/claude-statusline/ctxwin-${sid:-x}
		mkdir -p "${wcache%/*}"
		read -r cmodel clo chi 2>/dev/null <"$wcache"
		[ "$cmodel" = "${model// /_}" ] || clo= chi=
		read -r lo hi win < <(awk -v t="$tokens" -v p="$used" -v clo="$clo" -v chi="$chi" 'BEGIN {
			lo = t * 100 / (p + 0.5); hi = (p > 0.5) ? t * 100 / (p - 0.5) : 1e12
			if (clo != "" && clo + 0 > lo && clo + 0 <= hi) lo = clo + 0
			if (chi != "" && chi + 0 < hi && chi + 0 >= lo) hi = chi + 0
			split("1000000 200000 100000 50000 10000 1000 1", steps, " ")
			for (i = 1; i <= 7; i++) { w = int(lo / steps[i] + 0.999999) * steps[i]; if (w <= hi) break }
			printf "%d %d %d\n", lo, hi, w
		}')
		printf '%s %s %s\n' "${model// /_}" "$lo" "$hi" >"$wcache"
		if ((win > 33000)); then
			cp=$(awk -v t="$tokens" -v w="$win" 'BEGIN { printf "%.1f", t * 100 / (w - 33000) }')
			add l "$(pct "$cp")" "$(printf '%.0f%%' "$cp")"
		fi
	fi
else
	add l "${LBL}ctx$R ${LBL}—$R" "ctx —"
fi

# Ultra has no 5-hour limit worth watching: drop it and its reset countdown
plan=$(jq -r '.oauthAccount.planDisplayName // ""' "${CLAUDE_CONFIG_DIR:-$HOME}/.claude.json" 2>/dev/null)
[ "$plan" = Ultra ] && h5= h5reset=

# remain <epoch>: time left, rounded up to the minute: 39m, 2h05m, 3d04h
remain() {
	local s=$((${1%.*} - $(date +%s))) d h m
	((s < 0)) && s=0
	m=$(((s + 59) / 60)) h=$((m / 60)) d=$((m / 1440))
	if ((d > 0)); then printf '%dd%02dh' "$d" $((h % 24))
	elif ((h > 0)); then printf '%dh%02dm' "$h" $((m % 60))
	else printf '%dm' "$m"; fi
}

if [ -n "$h5reset" ]; then
	t=$(remain "$h5reset")
	add r "${LBL}reset$R $(fg sky)$t$R" "reset $t"
fi
[ -n "$h5" ] && add r "${LBL}5h$R $(pct "$h5")" "5h $(printf '%.0f%%' "$h5")"
if [ "$plan" = Ultra ] && [ -n "$d7" ] && [ -n "$d7reset" ]; then
	t=$(remain "$d7reset")
	add r "${LBL}reset$R $(fg sky)$t$R" "reset $t"
fi
[ -n "$d7" ] && add r "${LBL}7d$R $(pct "$d7")" "7d $(printf '%.0f%%' "$d7")"

# Fable weekly limit: not in the stdin JSON, so it comes from the OAuth usage
# endpoint (limits[] kind weekly_scoped, scope.model.display_name "Fable").
# Fetched in the background at most every 5 minutes into a cache; the line
# always shows the cached value, so it never waits on the network.
fcache=${XDG_CACHE_HOME:-$HOME/.cache}/claude-statusline/fable-weekly
mkdir -p "${fcache%/*}"
if [ ! -e "$fcache" ] || (($(date +%s) - $(stat -c %Y "$fcache" 2>/dev/null || stat -f %m "$fcache") >= 300)); then
	touch "$fcache" # claim this round so parallel runs don't fetch too
	(
		# macOS keeps the token in the keychain; elsewhere it is .credentials.json
		cred=$(security find-generic-password -s 'Claude Code-credentials' -w 2>/dev/null ||
			cat "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/.credentials.json" 2>/dev/null)
		tok=$(jq -r '.claudeAiOauth.accessToken // empty' <<<"$cred" 2>/dev/null)
		[ -n "$tok" ] || exit
		v=$(curl -sf -m 10 https://api.anthropic.com/api/oauth/usage \
			-H "Authorization: Bearer $tok" -H 'anthropic-beta: oauth-2025-04-20' |
			jq -r 'first(.limits[]? | select(.kind == "weekly_scoped" and .scope.model.display_name == "Fable") | .percent) // empty') || exit
		[ -n "$v" ] && printf '%s\n' "$v" >"$fcache.tmp" && mv "$fcache.tmp" "$fcache"
	) >/dev/null 2>&1 &
	disown
fi
fable=$(cat "$fcache" 2>/dev/null)
[ -n "$fable" ] && add r "${LBL}fable$R $(pct "$fable")" "fable $(printf '%.0f%%' "$fable")"

# Claude Code indents the status line by 2 and truncates 2 before the right
# edge (measured: COLUMNS=146 shows 142 columns of output)
cols=${COLUMNS:-0} margin=4
if [ -z "$right" ]; then
	printf '%s\n' "$left"
elif ((cols - margin - lw - rw >= 4)); then
	printf '%s%*s%s\n' "$left" $((cols - margin - lw - rw)) '' "$right"
else
	printf '%s%s%s\n' "$left" "$SEP" "$right"
fi

# line 2: directory and git branch; on the right, the session name (set with
# /rename; Claude Code sends it only once one is set), else the short session id
# widths are display columns (wc -L), since the name is often Japanese
# macOS wc -L counts bytes and ignores the last unterminated line.
dw() {
	/usr/bin/perl -CSDA -e '
		for (split //, $ARGV[0]) {
			next if /[\p{M}\p{Cf}\p{Cc}]/;
			$width += /[\p{East_Asian_Width=Wide}\p{East_Asian_Width=Fullwidth}]/ ? 2 : 1;
		}
		print $width // 0;
	' -- "$1"
}
d=${dir/#$HOME/\~}
line2="$(fg subtext0)$d$R" l2w=$(dw "$d")
if [ -n "$dir" ] && branch=$(git --no-optional-locks -C "$dir" symbolic-ref --short -q HEAD 2>/dev/null ||
	git --no-optional-locks -C "$dir" rev-parse --short HEAD 2>/dev/null); then
	line2+="$SEP$(fg mauve)$branch$R" l2w=$((l2w + 3 + $(dw "$branch")))
fi
name=${sname:-${sid:0:8}}
if [ -z "$name" ]; then
	printf '%s\n' "$line2"
	exit
fi
# right-align with a gap of at least 4; a name too long for that is cut
# with "…" instead of letting Claude Code truncate the whole line
room=$((cols - margin - l2w - 4))
nw=$(dw "$name")
if ((cols > 0 && nw > room)); then
	while ((${#name} > 0 && nw + 1 > room)); do
		name=${name:0:-1} nw=$(dw "$name")
	done
	[ -n "$name" ] && name+=… nw=$((nw + 1))
fi
if [ -z "$name" ]; then
	printf '%s\n' "$line2"
elif ((cols > 0)); then
	printf '%s%*s%s\n' "$line2" $((cols - margin - l2w - nw)) '' "$(fg "$ACCENT")$name$R"
else
	printf '%s%s%s\n' "$line2" "$SEP" "$(fg "$ACCENT")$name$R"
fi

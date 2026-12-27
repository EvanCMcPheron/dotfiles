function lb --description "List files with btrfs on-disk and exclusive sizes"
    # OnDisk:    compressed size of referenced extents, shared or not
    # Exclusive: data no other file shares, measured before compression
    set -l files $argv
    test (count $files) -eq 0; and set files *
    test (count $files) -eq 0; and return 0
    sudo -v; or return 1 # compsize needs root

    set -l sizes
    set -l disks
    set -l excls
    for f in $files
        set -l c (sudo compsize -x -- $f 2>/dev/null | awk '$1=="TOTAL"{print $5; print $3}')
        set -l e (btrfs filesystem du -s -- $f 2>/dev/null | awk 'NR==2{print $2}')
        test (count $c) -eq 2; or set c - -
        test -n "$e"; or set e -
        # Match eza's units: 10M -> 10Mi, 1.00MiB -> 1Mi, 0.00B -> 0
        set -l v (string replace -r '([KMGTPE])$' '$1i' -- $c $e | string replace -r 'B$' '' | string replace -r '\.0+(?=\D|$)' '')
        set -a sizes $v[1]
        set -a disks $v[2]
        set -a excls $v[3]
    end

    # Colors, and eza's icons and name styling, only when writing to a terminal
    set -l u ''
    set -l n ''
    set -l y ''
    set -l p ''
    set -l g ''
    set -l when never
    if isatty stdout
        set u (set_color --underline)
        set n (set_color normal)
        set y (set_color ffff2a) # ll's Size
        set p (set_color yellow) # ll's Blocksize
        set g (set_color 8eefff) # ll's Date Modified
        set when always
    end

    # Pad each column to its widest entry, header included
    set -l s (string pad -- "$u"Size"$n" $y$sizes$n)
    set -l d (string pad -- "$u"OnDisk"$n" $p$disks$n)
    set -l x (string pad -- "$u"Exclusive"$n" $g$excls$n)
    echo "$s[1] $d[1] $x[1] $u"Name"$n"
    for i in (seq (count $files))
        set -l j (math $i + 1)
        set -l name $files[$i]
        if command -q eza
            set name (command eza -d --color=$when --icons=$when -- $files[$i])
        end
        echo "$s[$j] $d[$j] $x[$j] $name"
    end
end

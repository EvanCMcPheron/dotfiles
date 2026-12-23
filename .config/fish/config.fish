# Environment variables
set -x QT_QPA_PLATFORMTHEME gtk2

set -x PATH /home/etanheinmik/.cargo/bin/ $PATH
set -x PATH /home/etanheinmik/classes/ece391/riscv/bin $PATH
set -x PATH /home/etanheinmik/.nix-profile/bin $PATH
set -x PATH /home/etanheinmik/ $PATH
set -x PATH /home/etanheinmik/.config/Utils/ $PATH

if status is-interactive
  function fish_user_key_bindings
    # Then execute the vi-bindings so they take precedence when there's a conflict.
    # Without --no-erase fish_vi_key_bindings will default to
    # resetting all bindings.
    # The argument specifies the initial mode (insert, "default" or visual).
    fish_vi_key_bindings --no-erase insert
end

  set -U fish_greeting
  set -g fish_cursor_default block
  set -g fish_cursor_insert line
  set -g fish_cursor_replace_one underscore
  set -g fish_cursor_visual block

  # Aliases
  alias h="start-hyprland"
  alias aur="pikaur"
  alias rebind-caps="sudo kanata -c ~/.config/kanata/config.kbd"
  alias conf="git --git-dir=$HOME/Projects/dotfiles.git --work-tree=$HOME"
  alias lazyconf="lazygit --git-dir=$HOME/Projects/dotfiles.git --work-tree=$HOME"
  alias restart-ashell="pkill ashell ; ashell"
  alias python-venv="source ~/PyVenv/bin/activate.fish"
  alias fzf="fzf --preview 'bat --style=numbers --color=always --line-range :500 {}'"
  alias nmls="nmcli device wifi list"
  alias nmcn="nmcli device wifi connect --ask"
  alias l="eza --icons -ab --group-directories-first --git --color-scale all --color always -lh -a -S"
  alias ll="eza --icons -ab --group-directories-first --git --color-scale all --color always -lh --sort=date -S"
  alias lt="eza --icons -ab --group-directories-first --git --color-scale all --color always -lb --sort=date -S --tree --level"
  alias cat="bat"

  source ~/PyVenv/bin/activate.fish

  # Git check and setup
  if not type -q git
      echo "git not installed, installing..."
      sudo pacman -Sy
      sudo pacman -S git
  end

  # Ensure ~/projects exists
  if not test -d "$HOME/Projects"
      echo "making projects directory..."
      mkdir $HOME/Projects
  end

  # Initialize bare dotfiles repo if missing
  set DOTFILES "$HOME/Projects/dotfiles.git"
  if not test -d $DOTFILES
      echo "init dotfiles bare git repo..."
      git init --bare $DOTFILES
  end

  # Git conf for dotfiles
  conf config status.showUntrackedFiles no

  # Yay installation
  if not type -q yay
      echo "Yay not installed, installing yay..."
      sudo pacman -Sy
      sudo pacman -S --needed git base-devel
      git clone https://aur.archlinux.org/yay.git
      cd yay
      makepkg -si
  end

  # eza installation
  if not type -q eza
      echo "Eza not installed, installing eza..."
      yay -S eza
  else
    alias ls="eza"
    alias l="eza -l --sort=time"
  end

  # zoxide installation
  if not type -q zoxide
      echo "Zoxide not installed, installing Zoxide..."
      yay -S zoxide-git
  end

  # Zoxide initialization
  zoxide init fish --cmd cd | source
      # Commands to run in interactive sessions can go here

  alias ding="pw-play ~/Music/ding.mp3"

  if not pgrep -f kanata > /dev/null
    kanata --cfg ~/.config/kanata/config.kbd & 
  end

  if not pgrep -f hyprland > /dev/null
    command start-hyprland
  end

  direnv hook fish | source

end

# >>> conda initialize >>>
# !! Contents within this block are managed by 'conda init' !!
if test -f /home/etanheinmik/miniforge3/bin/conda
    eval /home/etanheinmik/miniforge3/bin/conda "shell.fish" "hook" $argv | source
else
    if test -f "/home/etanheinmik/miniforge3/etc/fish/conf.d/conda.fish"
        . "/home/etanheinmik/miniforge3/etc/fish/conf.d/conda.fish"
    else
        set -x PATH "/home/etanheinmik/miniforge3/bin" $PATH
    end
end
# <<< conda initialize <<<

# Keep this after the conda block: conda wraps fish_prompt and drops the argument
# that tells starship the prompt is being redrawn on Enter
if status is-interactive
  starship init fish | source

  # Redraw the full prompt on Enter so its timestamp is the command's start time
  function starship_transient_prompt_func
    # Strip starship's leading "clear to end of screen" code: on this redraw it
    # would erase the command just typed, and fish wouldn't draw it again
    starship prompt $argv | string replace \e'[J' '' | string collect --no-trim-newlines
  end
  function starship_transient_rprompt_func
    starship prompt --right $argv
  end
  enable_transience
end

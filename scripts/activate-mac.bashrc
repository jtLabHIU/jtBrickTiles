# Settings of the shell that "jtBrickTiles activate" opens on macOS; bash reads this file in place of ~/.bashrc.
# A terminal of etrobo is a login shell there, so its prompt and completion are set by the files of login shells.
# Those files also reset PATH, so put back the one that the activation prepared.
activated_path="$PATH"
if [ -r /etc/profile ]; then
    . /etc/profile
fi
if [ -r "$HOME/.bash_profile" ]; then
    . "$HOME/.bash_profile"
fi
export PATH="$activated_path"
unset activated_path

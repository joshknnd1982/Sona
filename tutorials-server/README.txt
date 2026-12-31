Sona's audio tutorials
======================

People who record tutorials for Sona send them to Sona's own server, and
they are on https://sonalinux.com/tutorials/ a minute or two later, for
everyone. Nobody has to change the website.

Sending a tutorial
------------------

- Server: sonalinux.com. Port: 22. Kind: SFTP (the safe kind of FTP; plain
  FTP does not work). User name: tutorials.
- On Sona or another Linux, open this address in the file manager:
      sftp://tutorials@sonalinux.com/tutorials
  On Windows, WinSCP or FileZilla does the same.
- Copy the sound file in. MP3, M4A, M4B, AAC, Ogg, Opus, FLAC and WAV are
  shown; anything else is left out. MP3 plays in every web browser.
- The file's name is the title on the page: "Installing Sona.mp3" becomes
  "Installing Sona". Names go in order, so "1 Installing Sona.mp3" comes
  before "2 First steps.mp3".
- A folder becomes a heading with its files under it.
- To take a tutorial off the page, delete the file or give it another name.
- Keep your own copy. The server makes no backup of these files.

Everything sent here is public at once.

The parts
---------

- sona-tutorials-page: makes the page from what is in the folder.
  sona-tutorials-page.timer runs it once a minute. A file that changed in
  the last 45 seconds is still being sent, and waits.
- sshd.conf: the account "tutorials" can send files to that one folder,
  and nothing else.
- nginx-location.conf: gives out the page and the sound files. It follows
  no links, and gives out no other kinds of files.
- server-setup: installs or updates all of it. Run it on the server, as
  root, from a copy of this folder. Safe to run again.

Who may send
------------

Each person has a key of their own. Its public half is one line in
/etc/ssh/sona-tutorials.keys on the server. To stop someone, take that line
out.

Turning it off
--------------

On the server, as root: remove /etc/ssh/sshd_config.d/sona-tutorials.conf,
then "systemctl reload ssh". Nobody can send any more; the page stays.

Testing
-------

python3 checks/tutorials-page-test.py SONA-FOLDER

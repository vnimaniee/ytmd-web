# Synthetic audio fixtures

These files contain 0.1 seconds of generated silence, with no downloaded or
third-party recordings. `cover.jpg` and `cover.png` are generated 2-by-2 red
images. Tests copy each audio file to a temporary directory before editing it.
The checked-in fixtures require neither ffmpeg nor network access at test time.

Generated with ffmpeg 9.0.2. To recreate an audio file, run this command here,
substituting the codec and extension from the table:

```sh
ffmpeg -f lavfi -i anullsrc=r=48000:cl=mono -t 0.1 -map_metadata -1 -c:a CODEC -y silence.EXT
```

| Extension | Codec |
| --- | --- |
| mp3 | libmp3lame |
| flac | flac |
| m4a | aac |
| opus | libopus |
| ogg | libvorbis |
| wav | pcm_s16le |

WAV is a valid audio fixture used to verify the current unsupported-tagging path.
Recreate the two cover images with:

```sh
ffmpeg -f lavfi -i color=c=red:s=2x2 -frames:v 1 -update 1 -y cover.jpg
ffmpeg -f lavfi -i color=c=red:s=2x2 -frames:v 1 -update 1 -y cover.png
```

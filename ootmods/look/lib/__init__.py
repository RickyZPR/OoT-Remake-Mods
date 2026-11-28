# Game file codecs for the look mods (zstd, SARC, BYML, XLink2, BNTX, BFRES, RESTBL). Part of OoT Remake Mods.
"""Codecs used to build changed game files from the player's own romfs.

Needs the pip packages zstandard, numpy and Pillow; the texture code also needs texture2ddecoder (ASTC/BCn decode)
and astc-encoder-py (ASTC encode, imported as astc_encoder). Nothing here reads a fixed path: callers pass the romfs
folder or the bytes.
"""

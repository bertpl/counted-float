#! /bin/sh
# ------------------------------------------------------------------
# Stamp the release version onto the committed, version-independent
# splash image.
#
#   Input:  ./images/splash/splash.webp          (version-less base)
#   Output: ./images/splash_with_version.webp    (base + version)
#
# Run at release time (scripts/release.py); needs a local ImageMagick.
# ------------------------------------------------------------------

# --- check imagemagick version ---
echo "------ ImageMagick version info --------------------------------------------"
magick identify -version
echo "----------------------------------------------------------------------------"

# --- argument handling ---
DISPLAY_VERSION="$1"  # e.g. "v1.5.0"

# --- add version info below the package name in the image, left-aligned with the package name ---
magick -pointsize 126 -font "./images/splash/google_fonts_montserrat_bold.ttf" \
       "./images/splash/splash.webp" \
       -gravity NorthWest -fill "#EBECF4" -annotate +776+1368 "${DISPLAY_VERSION}" \
       -quality 95 -define webp:lossless=false \
       "./images/splash_with_version.webp"

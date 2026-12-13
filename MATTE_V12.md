# V12 local matte probe

**VERIFIED** [MediaPipe Selfie Landscape](https://huggingface.co/litert-community/MediaPipe-ImageSegmenter-Selfie-Landscape) reports Apache 2.0 for weights and publishes the SHA-256 pinned in `matting.py`. The local MD5 also matched the [official object](https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter_landscape/float16/1/selfie_segmenter_landscape.tflite) ETag. MediaPipe 0.10.35 wheel metadata specifies Apache 2.0. No weights or runtime binaries redistributed.

**PARTIAL** The opt-in worker helper accepts already decoded 16:9 RGB24 and matching straight RGBA effects. A separate CPU process runs MediaPipe on at most 60 frames up to 640×360, with a 768 MiB Windows job and 30 s timeout. Single dominant subject, confidence, size, centroid movement and aligned overlap checks reject the entire effect window on failure. Use only within one shot. This is mask smoothing, not recurrent video matting. The job limits resources but provides no AppContainer isolation. Keep this proof outside unattended private-media production.

**VERIFIED** [NASA public-domain still](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut), repeated four times. Inspected `D:\LeafRayData\temp\v12-matte\check.jpg`. Head occludes the test type correctly. Shoulder and collar edges are approximate. A black frame after the portrait triggers rejection. Moving masks and foreground layer order tested on arrays. **BLOCKED** Moving human footage, precise hair isolation, RVM weights, GPU/NPU qualification and Studio attachment.

**VERIFIED** Final worker probe with the shared inference mutex measured 35.4 ms total model time, 5.264 s wall time including loading and cleanup, 93,605,888 bytes peak job commit and aligned IoU 1.0 on repeated pixels. All five unique tests passed across the two environments. AG02 ran four with one skipped. Worker ran two with three skipped.

## Reproduce on this workstation

The optional dependency target supplements the existing AG02 environment's NumPy, Pillow and OpenCV. Omit unused audio and duplicate OpenCV dependencies. Use [the pinned still](https://raw.githubusercontent.com/scikit-image/scikit-image/v0.24.0/skimage/data/astronaut.png) in `D:\LeafRayData\temp\v12-matte`. Run from repo root with the existing V12 scratch root available.

```powershell
python -m pip install --target .venv/matte --only-binary=:all: --no-deps mediapipe==0.10.35 absl-py==2.3.1 flatbuffers==25.12.19 matplotlib==3.10.8 contourpy==1.4.0 cycler==0.12.1 fonttools==4.69.1 kiwisolver==1.5.1 pyparsing==3.3.3 python-dateutil==4.0.0 six==1.17.0 packaging==26.4 certifi==2026.11.20
$ag = 'D:\LeafRayData\ag02\py_env\Scripts\python.exe'
& $ag -B tests/fixture_v12_matte.py
& $ag -B -m unittest discover -s tests -p test_v12_matte.py -v
$env:LEAFRAY_V12_MATTE='1'
& D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_v12_matte.py -v
```

## V12 edge treatment

**PARTIAL** `segment(..., rim_rgb=bytes([36,202,255]))` adds a traveling highlight and ambient spill following the accepted silhouette, after the behind layer and before foreground graphics. The first portrait proof had an isolated highlight on the background rocket. Restricting mask support to the dominant component and its soft margin removed that speck in `D:\LeafRayData\temp\v12-matte\rim-clean.png`. Color and placement are engineering examples. The collar remains imperfect. One frame measured 11.2 ms inference, 3.757 s cold and 105,943,040 bytes peak job commit. Six targeted checks passed after cleanup, including synthetic translation, disconnected speck rejection, layer order and public-still inference. No real movement or Studio attachment demonstrated.

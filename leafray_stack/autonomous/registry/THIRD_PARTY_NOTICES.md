# Resource provenance

This kit assembles original workspace workflows, design guidance, templates, and
card implementations for students. New pipeline resources exclude private source recordings and private reference
screenshots. The original kit's previously published example media and
brand assets remain unchanged; their inclusion does not grant third-party rights.

- HyperFrames: https://github.com/heygen-com/hyperframes (Apache-2.0).
  The hyperframes, hyperframes-cli, hyperframes-registry, and gsap skill packages
  were bundled with the original workspace from the HyperFrames skill ecosystem.
  The upstream Apache license is included in licenses/HYPERFRAMES-LICENSE.
- GSAP is installed from npm; its own license applies. See the license files in
  node_modules/gsap and https://gsap.com/community/standard-license/.
- Some library styles reference Google Fonts. Font licenses remain with their
  publishers. Install and preserve applicable licenses when localizing fonts.
- Vox, Kallaway, and Infinite are aesthetic reference names. These templates are
  not official brand assets or endorsed by those creators or organizations.

No blanket relicensing of third-party components is implied. See LICENSE for the
MIT permission for the original kit material. Imported pipeline resources
retain the grant in licenses/PIPELINE-USE-PERMISSION.txt. This includes the added
pipeline skills, style library, templates, shared editing tools, and new short-form
workflow. Third-party notices override these grants for their respective assets.

Library names, handles, statistics, and source labels inside cards are illustrative
placeholders. Replace them with your own verified copy before publishing a video.

The three videos in examples/showcase were also explicitly supplied by Nate for
public inclusion as finished-output references. They retain their existing asset
rights; inclusion does not grant rights to third-party brands or embedded media.

## LeafRay V10 adaptations

- nateherkai/herk-edit-kit 10511e5af86fc47756ea89803b397422e2d89284. Twelve 02-kallaway tier 2 labels and tokens use system fonts and locally resolved GSAP. Unicode matching added to find-cut-candidates. Beatgrid supports JSON frame output. See LICENSE and PIPELINE-USE-PERMISSION.txt alongside this file.
- heygen-com/hyperframes 7da3bd2d08d70781dfbd00aa60e9b11bbf62d72a. Banner adapts the lower-third-bild block with local typography, timing, copy and styling.
- heygen-com/hyperframes-community-skills ba7a0bb6d3567d124c51f6074625043bfe0b32eb. Seam metrics adapt visibility and velocity from vox-explainer for rendered-frame checks. Both HeyGen adaptations use Apache-2.0.txt.

## LeafRay V11 adaptations

The additional 02-kallaway cards listed in qualified.json are modified from the same pinned Herk source under PIPELINE-USE-PERMISSION.txt. Variable slots replace demonstration copy. They share the V10 local tokens and GSAP adapter. Original source hashes are in inventory.csv. Each batch verdict in batch-review.json refers to the source path. Disabled entries are not available at runtime.

Reference shot statistics adapt Kevin Bahrabadi's open-edits study.py under OpenEdits-LICENSE.txt.

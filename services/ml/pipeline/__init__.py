"""CarbonScan AI ML Pipeline.

8 steps from raw point cloud to carbon estimation:
1. Ground classification (lowest returns per cell, checked against a slope limit)
2. Height normalization (inverse-distance ground surface)
3. Canopy Height Model (kept for the baseline method, not run)
4. Individual Tree Detection (shortest paths from stems)
5. Wood-Leaf separation (tlsep)
6. Diameter, height and volume (circle fit, top point, tracked stem)
7. Species classification (not implemented; the caller names the species)
8. Allometric carbon calculation (Chave 2014, T-VER on request)

See docs/ml/PIPELINE.md for details.
"""

__version__ = "0.1.0"

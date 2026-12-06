# Geospatial PDF test fixtures

These PDFs are unmodified copies from the [GDAL autotest suite](https://github.com/OSGeo/gdal/tree/5d190fda3d58bee3e39176693b1deed7ec6238d4/autotest/gdrivers/data/pdf),
verified against upstream commit `5d190fda3d58bee3e39176693b1deed7ec6238d4` on 2026-10-31.
They are test resources and are not packaged in the app.

They retain their upstream licensing; the project's MIT license does not
relicense them. The full [upstream GDAL licensing file](../../../../../licenses/GDAL-LICENSE.txt)
is preserved, including its general MIT-style permission notice. Copyright
remains with the respective upstream authors. GDAL itself is not an app
dependency.

| File | SHA-256 |
| --- | --- |
| `adobe_style_geospatial.pdf` | `8492c975c7dd68977566d95b0c1f0db2a24d464bf2105612e20799b04485766b` |
| `test_iso32000.pdf` | `c57b35f6820dcb7d08ae273ed39e935f91af1c9594f99bfb3b3da05ed0197da1` |
| `test_ogc_bp.pdf` | `ec2a34f853a4d5bf86ccf6a7170439b5c89e9a6a674db965ba7d762cbea3a93b` |
| `test_pdf_composition_raster_georeferenced.pdf` | `7c6c4f0fe4d529165128f27483634ec73ceea06a4fe8f95f8c6e1e960e911db7` |

## Fixtures written for PathCast (not from GDAL)

Tiny PDFs with a georeferencing dictionary and no page content, written for `OldMapsTest` and
`OldDatumTest`. Expected positions in those tests come from PROJ (`cs2cs`), not from the app's code.

| File | What it is |
| --- | --- |
| `usgs_topoview_polyconic.pdf` | The georeferencing of the USGS TopoView 1947 Oakland East quad: OGC LGIDict, American polyconic, NAD27 |
| `lgi_geographic_nad27.pdf` | OGC LGIDict, geographic degrees on NAD27 |
| `lgi_utm_nad27.pdf` | OGC LGIDict, UTM zone 10N on NAD27 |
| `iso_nad27.pdf` | ISO 32000 viewport with a NAD27 GCS (EPSG 4267), in California |
| `iso_nad27_alaska.pdf` | The same near Fairbanks, where the shift isn't applied |

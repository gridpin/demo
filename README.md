# GridPin live demo

The source of the live demo at https://gridpin.streamlit.app: GridPin, an offline geocoder with one data file per
country, in a small Streamlit app. Type an address or a point, or click the map; upload a CSV of up to 1 000 addresses and
download it back with the answer columns of `gridpin batch`.

The engine, the data files and the documentation live in https://github.com/gridpin/gridpin; this repository
holds only the demo, built from there.

## Run it yourself

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The first answer for a country downloads its data file once; after that nothing leaves your machine. On the hosted
demo your query goes to Streamlit's server.

The basemap is CARTO when the app has the secret `CARTO_BASEMAPS_KEY`, and OpenStreetMap without it.

## License

Apache-2.0, see LICENSE. Map data: CARTO and OpenStreetMap contributors. Address data: see
https://github.com/gridpin/gridpin/blob/main/ATTRIBUTIONS.md

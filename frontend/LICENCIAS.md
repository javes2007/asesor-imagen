# Inventario de licencias y atribuciones — ASESOR DE IMAGEN

Revisión realizada el 9 de diciembre de 2026 sobre los recursos declarados en el frontend y backend de la rama `main`.

## Recursos identificados

- **Bricolage Grotesque**: tipografía cargada desde Google Fonts. El proyecto oficial declara SIL Open Font License 1.1 (OFL). Se puede usar e incrustar respetando la licencia y sus avisos. Fuente: https://github.com/ateliertriay/bricolage
- **DM Sans**: tipografía cargada desde Google Fonts. El repositorio oficial de Google Fonts declara SIL Open Font License 1.1. Fuente: https://github.com/google/fonts/tree/main/ofl/dmsans
- **Firebase JavaScript SDK 10.12.2**: biblioteca servida desde el CDN oficial de Firebase; el repositorio declara Apache-2.0, con la excepción de protobuf bajo BSD-3-Clause. Fuente: https://github.com/firebase/firebase-js-sdk/blob/main/LICENSE
- **Open-Meteo**: servicio de geocodificación y clima. Los datos publicados por la API se ofrecen bajo CC BY 4.0 y requieren atribución. La API gratuita se limita a usos no comerciales; para uso comercial se debe contratar el plan correspondiente. Atribución recomendada: “Weather data by Open-Meteo”. Términos: https://open-meteo.com/en/terms · Licencia: https://open-meteo.com/en/license
- **Google Gemini API**: servicio externo, no un recurso de código o imagen con licencia redistribuible. Se aplican los términos de Gemini API y las condiciones de tratamiento de datos según el tipo de servicio/cuota: https://ai.google.dev/gemini-api/terms
- **Imágenes**: en la interfaz actual no se identificaron imágenes de stock ni fotografías externas embebidas. La fotografía de análisis la aporta el usuario.

## Código propio del repositorio

No se encontró un archivo `LICENSE` en la raíz del repositorio al momento de la revisión. Por tanto, no se debe presentar el código propio como software de código abierto ni asumir que terceros tienen permiso para copiarlo, modificarlo o redistribuirlo. El propietario debe elegir y añadir una licencia expresa si desea conceder esos derechos.

## Observaciones antes de un lanzamiento público

1. Mantener las atribuciones y avisos de las bibliotecas de terceros cuando se distribuyan sus archivos.
2. Si el servicio se monetiza, revisar el plan de Open-Meteo: la API gratuita no autoriza uso comercial.
3. Revisar el tipo de cuota de Gemini. En cuota gratuita/no pagada, los términos vigentes permiten el uso del contenido para mejorar servicios y posible revisión humana. No solicitar fotos sensibles o confidenciales.
4. Esta lista cubre las dependencias externas visibles en los archivos revisados; no sustituye un análisis automatizado de todas las dependencias Python, sus versiones y licencias transitivas.

# ¿Puede una red neuronal predecir la bolsa?

Este proyecto mide cuánto mejora una red neuronal recurrente (GRU) a la predicción más simple posible. Combina el comportamiento del mercado con los datos financieros de cada empresa, se reentrena de forma automática y muestra sus aciertos y errores en un dashboard.

El objetivo es aprender y medir bien la dificultad del problema. **No es una recomendación de inversión.**

> **Estado:** en diseño. Todavía no hay código ni resultados.

## Qué se predice

El retorno logarítmico de cada acción a 5 sesiones, menos el del S&P 500 (ETF `SPY`):

```
y(t) = log(C[t+5] / C[t]) - log(SPY[t+5] / SPY[t])
```

`C` es el precio de cierre ajustado. Al restar el mercado, el modelo tiene que aprender qué distingue a cada empresa, no si la bolsa subió.

La predicción se calcula tras el cierre del día `t`, solo con información disponible en ese momento.

## Datos

Todas las fuentes ofrecen API o descarga directa, así que **no hace falta scraping**.

| Fuente | Qué aporta | Acceso | Salida |
|---|---|---|---|
| [Alpaca](https://docs.alpaca.markets/docs/about-market-data-api) | Velas diarias de acciones y ETF desde 2016 | Clave gratuita | `data/raw/prices/` |
| [SEC EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | Cuentas trimestrales y anuales | Sin clave; hay que identificarse en el `User-Agent` | `data/raw/fundamentals/` |
| [FRED](https://fred.stlouisfed.org/docs/api/fred/) | VIX y tipos de interés | Clave gratuita | `data/raw/macro/` |

### Empresas de la primera versión

20 empresas grandes de EE. UU. No se incluyen bancos ni aseguradoras porque su contabilidad no es comparable.

| Sector | Tickers |
|---|---|
| Tecnología y comunicación | AAPL, MSFT, NVDA, ADBE, GOOGL |
| Consumo | AMZN, TSLA, HD, PG, KO, WMT, COST |
| Salud | JNJ, PFE, MRK |
| Energía | XOM, CVX |
| Industria | CAT, UNP, LMT |

Contexto: `SPY` y los ETF sectoriales `XLK`, `XLC`, `XLY`, `XLP`, `XLV`, `XLE` y `XLI`.

### 1. Precios (Alpaca)

- Endpoint: `GET https://data.alpaca.markets/v2/stocks/bars`
- Parámetros: `timeframe=1Day`, `feed=sip`, `start=2016-01-01`
- Se descarga dos veces:
  - `adjustment=all`, para calcular retornos sin saltos por splits o dividendos.
  - `adjustment=raw`, para calcular la capitalización con el precio real de cada día.
- La respuesta viene paginada: hay que seguir `next_page_token` hasta que sea nulo.

### 2. Datos de empresa (SEC EDGAR)

1. Traducir cada ticker a su identificador CIK con `https://www.sec.gov/files/company_tickers.json`.
2. Descargar `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json`, con el CIK rellenado con ceros hasta 10 dígitos.
3. Extraer estos conceptos:

| Dato | Etiqueta XBRL |
|---|---|
| Ventas | `RevenueFromContractWithCustomerExcludingAssessedTax`, `Revenues` o `SalesRevenueNet` |
| Beneficio neto | `NetIncomeLoss` |
| Patrimonio | `StockholdersEquity` |
| Activos | `Assets` |
| Pasivos | `Liabilities`, o activos menos patrimonio si falta |
| Acciones en circulación | `dei:EntityCommonStockSharesOutstanding` |

La SEC limita el acceso a 10 peticiones por segundo. Para ampliar a cientos de empresas conviene usar el ZIP diario `companyfacts.zip`.

**Problemas conocidos:**

- **Las etiquetas cambian** entre empresas y años, así que se prueban en orden de prioridad.
- **Hay cifras acumuladas.** Un 10-Q puede incluir datos de 3, 6 y 9 meses; se distinguen por `start` y `end`.
- **El cuarto trimestre no suele publicarse suelto.** Se obtiene restando al año los nueve primeros meses.
- **Un mismo dato aparece en varios informes.** Se guardan todas las versiones con su fecha `filed`, para saber qué se conocía cada día.
- **Varias clases de acciones.** En empresas como GOOGL, el número de acciones puede faltar o venir incompleto; hay que revisarlo a mano.

### 3. Contexto económico (FRED)

Series `VIXCLS` (VIX), `DGS2` y `DGS10` (tipos a 2 y 10 años). Se usan con un día de retraso porque pueden publicarse después del cierre.

## Dataset final

Una fila por empresa y día, guardada en `data/processed/dataset.parquet`.

| Grupo | Variables |
|---|---|
| Mercado | Retornos a 1, 5 y 20 días; volatilidad a 20 días; volumen relativo; rango máximo-mínimo |
| Empresa | Crecimiento anual de ventas, margen neto, ROE, pasivos/activos, beneficio/capitalización |
| Contexto | Retornos de SPY y del sector, VIX, tipo a 10 años, diferencia 10-2 años |
| Calendario | Días desde la última presentación de cuentas |

Se usa beneficio/capitalización en lugar del PER porque sigue teniendo sentido cuando hay pérdidas.

### Cómo se evita mirar al futuro

- Las cuentas se unen por **fecha de presentación** (`filed`), nunca por fin de trimestre, y se usan desde la sesión siguiente.
- Los precios se normalizan con estadísticas calculadas solo en entrenamiento.
- Las particiones respetan el orden temporal, con 5 sesiones de separación entre ellas para que los objetivos no se solapen.

```python
# filed_next = primera sesión posterior a la presentación
dataset = pd.merge_asof(
    prices.sort_values("date"),
    fundamentals.sort_values("filed_next"),
    left_on="date",
    right_on="filed_next",
    by="ticker",
    direction="backward",
)
```

### Comprobaciones automáticas

- No hay duplicados de empresa y día.
- En todas las filas, `filed < date`.
- No faltan sesiones respecto al calendario de la bolsa.
- Los retornos diarios superiores al 25 % se revisan a mano.
- Se informa del porcentaje de valores ausentes por variable y empresa.

## Modelos

| Modelo | Papel |
|---|---|
| Naive: exceso de retorno igual a cero | Referencia que hay que batir |
| Regresión Ridge | Referencia lineal |
| LightGBM | Referencia no lineal |
| **GRU + red densa** | Modelo principal |

La GRU lee los últimos 60 días de mercado y contexto. Una red densa pequeña lee los datos de la empresa. Ambas salidas se concatenan para predecir. Se entrena un único modelo para todas las empresas.

## Evaluación

| Tramo | Periodo |
|---|---|
| Entrenamiento | 2016-2022 |
| Validación | 2023-2024 |
| Test | 2025 en adelante; se consulta una sola vez, al final |

- **Mejora frente al naive:** `1 - MAE_modelo / MAE_naive`
- **Information Coefficient:** correlación de Spearman diaria entre predicción y resultado
- **Acierto de dirección**, con intervalo de confianza que tenga en cuenta el solapamiento

### Experimentos

1. **La trampa del precio:** predecir el precio directamente y comprobar que no mejora al naive.
2. **Control con ruido:** entrenar con objetivos desordenados; la mejora debe desaparecer.
3. **Con y sin datos de empresa:** medir cuánto aportan.
4. **Volatilidad:** comprobar si es más predecible que el retorno.
5. **Historial:** comparar todos los datos con solo los últimos 3-5 años.
6. **Costes:** simular las predicciones con y sin comisiones.

### Resultados

Pendientes.

## Reentrenamiento automático

1. **Cada día:** descargar, validar, predecir y completar los resultados ya conocidos.
2. **Cada mes:** entrenar un modelo candidato.
3. **Comparar** candidato, modelo actual y naive en un tramo reciente que ninguno haya visto al entrenar.
4. **Sustituir** el modelo solo si el candidato gana por un margen fijado de antemano.

## Dashboard

Backend en FastAPI y frontend en React: predicción frente a resultado, mejora acumulada frente al naive, métricas en ventana móvil y versión del modelo activo. Una sección aparte mostrará una demo en vivo con velas de 1 minuto.

## Estructura prevista

```
├── data/
│   ├── raw/                  # descargas originales, sin modificar
│   └── processed/            # dataset final
├── src/
│   ├── download_prices.py
│   ├── download_fundamentals.py
│   ├── download_macro.py
│   ├── build_dataset.py
│   ├── train.py
│   ├── evaluate.py
│   └── predict.py
├── dashboard/
│   ├── backend/               # API en FastAPI
│   └── frontend/              # interfaz en React
├── tests/
├── .env.example
├── requirements.txt
└── README.md
```

## Configuración

Crear un archivo `.env` (incluido en `.gitignore`):

```
ALPACA_API_KEY=
ALPACA_SECRET_KEY=
FRED_API_KEY=
SEC_USER_AGENT=Nombre correo@ejemplo.com
```

## Limitaciones

- **Sesgo de supervivencia:** las 20 empresas se han elegido hoy, sabiendo que les ha ido bien. Los resultados no representan al mercado completo.
- **Pocos datos independientes:** las acciones se mueven juntas y los objetivos a 5 días se solapan.
- **Mercado cambiante:** lo aprendido en 2016 puede no servir ahora.
- **Condiciones de uso:** los datos de precios no se publican en el repositorio; cada persona debe descargarlos con su propia clave.

## Hoja de ruta

- [ ] Descargar precios, cuentas y datos económicos
- [ ] Construir y validar el dataset con 20 empresas
- [ ] Evaluar naive, Ridge y LightGBM
- [ ] Entrenar la GRU
- [ ] Completar los experimentos
- [ ] Automatizar el reentrenamiento
- [ ] Publicar el dashboard
- [ ] Ampliar a 300-500 empresas

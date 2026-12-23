// Pega este código completo en Google Sheets > Extensiones > Apps Script
// Luego haz clic en Implementar > Nueva implementación > Aplicación web
// Ejecutar como: Yo | Quién tiene acceso: Cualquier persona

const NOMBRE_HOJA = "Ordenes";
const TOKEN_SECRETO = "CristinaReels2026"; // Debe coincidir con tu Secrets de Streamlit y config_local.json

function responderJSON(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function obtenerHoja() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const hoja = ss.getSheetByName(NOMBRE_HOJA);
  if (!hoja) throw new Error("No se encontró la pestaña '" + NOMBRE_HOJA + "'");
  return hoja;
}

function doGet(e) {
  try {
    const token = (e && e.parameter && e.parameter.token) ? e.parameter.token : "";
    if (token !== TOKEN_SECRETO) {
      return responderJSON({ ok: false, error: "Token inválido" });
    }

    const hoja = obtenerHoja();
    const datos = hoja.getDataRange().getValues();
    if (datos.length <= 1) {
      return responderJSON({ ok: true, rows: [] });
    }

    const encabezados = datos[0].map(String);
    const filas = [];
    for (let i = 1; i < datos.length; i++) {
      const filaObj = { _row_index: i + 1 };
      let tieneDatos = false;
      for (let j = 0; j < encabezados.length; j++) {
        const val = datos[i][j];
        if (val !== "" && val !== null) tieneDatos = true;
        filaObj[encabezados[j]] = val instanceof Date ? Utilities.formatDate(val, Session.getScriptTimeZone(), "yyyy-MM-dd HH:mm") : String(val);
      }
      if (tieneDatos) filas.push(filaObj);
    }

    return responderJSON({ ok: true, rows: filas });
  } catch (err) {
    return responderJSON({ ok: false, error: err.message });
  }
}

function doPost(e) {
  try {
    const body = JSON.parse(e.postData.contents);
    if (body.token !== TOKEN_SECRETO) {
      return responderJSON({ ok: false, error: "Token inválido" });
    }

    const hoja = obtenerHoja();
    const accion = body.action;

    if (accion === "append") {
      hoja.appendRow(body.row);
      return responderJSON({ ok: true, message: "Fila agregada" });
    }

    if (accion === "update") {
      const rowIndex = Number(body.row_index);
      const updates = body.updates || {};
      const encabezados = hoja.getRange(1, 1, 1, hoja.getLastColumn()).getValues()[0].map(String);

      for (const [colNombre, valor] of Object.entries(updates)) {
        const colIdx = encabezados.indexOf(colNombre);
        if (colIdx !== -1) {
          hoja.getRange(rowIndex, colIdx + 1).setValue(valor);
        }
      }
      return responderJSON({ ok: true, message: "Fila actualizada" });
    }

    return responderJSON({ ok: false, error: "Acción no reconocida: " + accion });
  } catch (err) {
    return responderJSON({ ok: false, error: err.message });
  }
}

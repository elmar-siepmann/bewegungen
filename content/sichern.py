"""Notebooks aus dem Browser sichern, ohne Download.

Auf dem iPad laedt Safari keine Dateien aus JupyterLite herunter. Diese
Funktion liest deshalb die geaenderten Notebooks direkt aus dem Speicher des
Browsers (IndexedDB) und zeigt fuer jedes einen Knopf. Der Knopf oeffnet das
Teilen-Menue des Geraets ("In Dateien sichern", AirDrop, Mail ...). Klappt das
nicht, kann man den Inhalt in die Zwischenablage kopieren.

Benutzung (im Notebook 00_sichern.ipynb):

    from sichern import sichern
    sichern()

Wichtig: Vorher das Notebook, das man sichern will, speichern (Disketten-
Symbol). Gesichert wird der zuletzt gespeicherte Stand. Notebooks, die nie
veraendert wurden, liegen nicht im Browser und tauchen nicht auf; sie stehen
ohnehin unveraendert auf der Webseite.
"""

import json
import os
import uuid

from IPython.display import HTML, display


def zurueckholen():
    """Hochgeladene Sicherungen wieder zu Notebooks machen.

    Beim Sichern aendert das iPad manchmal den Namen (haengt z. B. .txt oder
    .json an oder laesst die Endung weg). Nach dem Hochladen oeffnet sich die
    Datei dann als Text mit geschweiften Klammern. Diese Funktion prueft jede
    Datei, die nicht auf .ipynb endet, ob ein Notebook drinsteckt, und
    speichert es unter einem Namen mit der Endung .ipynb.
    """
    gefunden = 0
    gesehen = []
    for ordner, _, dateien in os.walk("."):
        for datei in dateien:
            pfad = os.path.join(ordner, datei)
            gesehen.append(pfad[2:] if pfad.startswith("./") else pfad)
            if datei.endswith(".ipynb"):
                continue
            try:
                if os.path.getsize(pfad) > 20_000_000:
                    continue
                with open(pfad, encoding="utf-8") as f:
                    nb = json.load(f)
            except (OSError, ValueError, UnicodeDecodeError):
                continue
            if not (isinstance(nb, dict) and "cells" in nb and "nbformat" in nb):
                continue
            name = datei
            while name.lower().endswith((".txt", ".json")):
                name = name.rsplit(".", 1)[0]
            if name.lower().endswith(".ipynb"):
                name = name[:-6]
            name = name.strip() + ".ipynb"
            ziel = os.path.join(ordner, name)
            if os.path.exists(ziel):
                ziel = ziel[:-6] + "_zurueck.ipynb"
            with open(ziel, "w", encoding="utf-8") as f:
                json.dump(nb, f, ensure_ascii=False, indent=1)
            os.remove(pfad)
            print(f"{datei!r}  ->  {os.path.basename(ziel)!r}")
            gefunden += 1
    if gefunden:
        print("Fertig. Falls die Datei links noch nicht auftaucht: Dateibrowser aktualisieren (Kreispfeil).")
        return
    print("Keine Sicherung gefunden. Diese Dateien sehe ich:")
    for pfad in sorted(gesehen):
        if not pfad.lower().endswith(".pdf"):
            print("   ", repr(pfad))
    print("Steht deine hochgeladene Datei nicht dabei, lade sie in denselben Ordner wie dieses Notebook hoch.")


def einfuegen():
    """Ein Notebook aus kopiertem Text wiederherstellen.

    Zeigt ein Textfeld. Dort den Text einfuegen, den man frueher mit
    "Inhalt kopieren" gesichert hat, einen Namen eingeben und auf den Knopf
    tippen. Das Notebook wird direkt in den Speicher des Browsers geschrieben.
    """
    kennung = "e" + uuid.uuid4().hex[:8]
    display(HTML(_EINFUEGEN.replace("KENNUNG", kennung)))


_EINFUEGEN = r"""
<div id="KENNUNG" style="font-family: sans-serif; font-size: 16px;">
  <div>1. Gesicherten Text hier einfügen (lange tippen → Einsetzen):</div>
  <textarea class="text" rows="6" style="width: 95%; font-size: 14px; margin: 6px 0;"></textarea>
  <div>2. Name des Notebooks:
    <input class="name" type="text" value="zurueckgeholt.ipynb" style="font-size: 16px; width: 60%;">
  </div>
  <button class="los" style="font-size: 16px; padding: 8px 14px; margin: 8px 0; border-radius: 6px; border: 1px solid #888; background: #f2f2f2;">3. Als Notebook speichern</button>
  <div class="meldung" style="font-size: 14px; color: #555;"></div>
</div>
<script>
(function () {
  const box = document.getElementById("KENNUNG");
  const meldung = box.querySelector(".meldung");

  function anfrage(r) {
    return new Promise(function (ok, fehler) {
      r.onsuccess = function () { ok(r.result); };
      r.onerror = function () { fehler(r.error); };
    });
  }

  async function speicherDb() {
    let namen = [];
    if (indexedDB.databases) {
      try { namen = (await indexedDB.databases()).map(function (d) { return d.name; }); } catch (e) {}
    }
    namen.sort(function (a, b) { return (b.indexOf("JupyterLite") >= 0) - (a.indexOf("JupyterLite") >= 0); });
    if (namen.indexOf("JupyterLite Storage") < 0) { namen.push("JupyterLite Storage"); }
    for (const name of namen) {
      const db = await anfrage(indexedDB.open(name));
      if (db.objectStoreNames.contains("files")) { return db; }
      db.close();
    }
    throw new Error("Speicher von JupyterLite nicht gefunden");
  }

  box.querySelector(".los").onclick = async function () {
    try {
      const text = box.querySelector(".text").value.trim();
      let name = box.querySelector(".name").value.trim().replace(/\.(txt|json)$/i, "");
      if (!name) { name = "zurueckgeholt"; }
      if (!/\.ipynb$/i.test(name)) { name += ".ipynb"; }
      if (name.indexOf("/") >= 0) { meldung.textContent = "Bitte keinen Schrägstrich im Namen."; return; }
      let nb;
      try { nb = JSON.parse(text); } catch (e) {
        meldung.textContent = "Das ist kein vollständiger Notebook-Text. Wurde alles eingefügt (beginnt mit { und endet mit })?";
        return;
      }
      if (!nb || !nb.cells || !nb.nbformat) { meldung.textContent = "Der Text enthält kein Notebook."; return; }
      const db = await speicherDb();
      const vorhanden = await anfrage(db.transaction("files", "readonly").objectStore("files").get(name));
      if (vorhanden) {
        db.close();
        meldung.textContent = "Es gibt schon eine Datei " + name + ". Bitte einen anderen Namen wählen.";
        return;
      }
      const jetzt = new Date().toISOString();
      const eintrag = {
        name: name, path: name, created: jetzt, last_modified: jetzt,
        format: "json", mimetype: "application/json", content: nb,
        size: new TextEncoder().encode(JSON.stringify(nb)).length,
        writable: true, type: "notebook"
      };
      const tx = db.transaction("files", "readwrite");
      tx.objectStore("files").put(eintrag, name);
      await new Promise(function (ok, fehler) { tx.oncomplete = ok; tx.onerror = function () { fehler(tx.error); }; });
      db.close();
      meldung.textContent = "Gespeichert als " + name + ". Dateibrowser links aktualisieren (Kreispfeil) oder Seite neu laden.";
    } catch (e) {
      meldung.textContent = "Fehler: " + e;
    }
  };
})();
</script>
"""


def sichern():
    kennung = "s" + uuid.uuid4().hex[:8]
    display(HTML(_VORLAGE.replace("KENNUNG", kennung)))


_VORLAGE = r"""
<div id="KENNUNG" style="font-family: sans-serif; font-size: 16px;">
  <div class="meldung">Suche gespeicherte Notebooks ...</div>
  <div class="liste" style="margin-top: 8px;"></div>
</div>
<script>
(function () {
  const box = document.getElementById("KENNUNG");
  const meldung = box.querySelector(".meldung");
  const liste = box.querySelector(".liste");

  function oeffne(name) {
    return new Promise(function (ok, fehler) {
      const anfrage = indexedDB.open(name);
      anfrage.onsuccess = function () { ok(anfrage.result); };
      anfrage.onerror = function () { fehler(anfrage.error); };
    });
  }

  function alleEintraege(db) {
    return new Promise(function (ok, fehler) {
      const ergebnis = [];
      const tx = db.transaction("files", "readonly");
      const anfrage = tx.objectStore("files").openCursor();
      anfrage.onsuccess = function () {
        const cursor = anfrage.result;
        if (cursor) { ergebnis.push([cursor.key, cursor.value]); cursor.continue(); }
        else { ok(ergebnis); }
      };
      anfrage.onerror = function () { fehler(anfrage.error); };
    });
  }

  async function datenbanken() {
    let namen = [];
    if (indexedDB.databases) {
      try { namen = (await indexedDB.databases()).map(function (d) { return d.name; }); }
      catch (e) { namen = []; }
    }
    if (namen.length === 0) { namen = ["JupyterLite Storage"]; }
    return namen;
  }

  function alsText(wert) {
    let inhalt = wert && wert.content !== undefined ? wert.content : wert;
    if (typeof inhalt === "string") { return inhalt; }
    return JSON.stringify(inhalt, null, 1);
  }

  function knopf(beschriftung) {
    const k = document.createElement("button");
    k.textContent = beschriftung;
    k.style.cssText = "font-size: 16px; padding: 8px 14px; margin: 4px 8px 4px 0; border-radius: 6px; border: 1px solid #888; background: #f2f2f2;";
    return k;
  }

  function teilbareDatei(name, text) {
    const versuche = [
      new File([text], name, { type: "application/json" }),
      new File([text], name, { type: "text/plain" }),
      new File([text], name + ".txt", { type: "text/plain" })
    ];
    if (!navigator.canShare) { return null; }
    for (const f of versuche) {
      try { if (navigator.canShare({ files: [f] })) { return f; } } catch (e) {}
    }
    return null;
  }

  function zeile(name, text) {
    const z = document.createElement("div");
    z.style.cssText = "border-top: 1px solid #ddd; padding: 6px 0;";
    const titel = document.createElement("div");
    titel.innerHTML = "<b>" + name + "</b>";
    z.appendChild(titel);
    const status = document.createElement("div");
    status.style.cssText = "font-size: 14px; color: #555;";

    const datei = teilbareDatei(name, text);
    if (datei) {
      const k = knopf("Teilen / In Dateien sichern");
      k.onclick = function () {
        navigator.share({ files: [datei], title: name })
          .then(function () { status.textContent = "Geteilt."; })
          .catch(function (e) { status.textContent = "Nicht geteilt: " + e.name; });
      };
      z.appendChild(k);
    }
    const k2 = knopf("Inhalt kopieren");
    k2.onclick = function () {
      navigator.clipboard.writeText(text)
        .then(function () { status.textContent = "Kopiert. Jetzt z. B. in eine Notiz oder Mail einfügen."; })
        .catch(function (e) { status.textContent = "Kopieren ging nicht: " + e.name; });
    };
    z.appendChild(k2);
    if (!datei) {
      status.textContent = "Teilen wird von diesem Browser nicht unterstützt, nur Kopieren.";
    }
    z.appendChild(status);
    liste.appendChild(z);
  }

  (async function () {
    try {
      let gefunden = 0;
      for (const name of await datenbanken()) {
        let db;
        try { db = await oeffne(name); } catch (e) { continue; }
        if (!db.objectStoreNames.contains("files")) { db.close(); continue; }
        const eintraege = await alleEintraege(db);
        db.close();
        eintraege.sort(function (a, b) { return String(a[0]).localeCompare(String(b[0])); });
        for (const [pfad, wert] of eintraege) {
          if (!String(pfad).endsWith(".ipynb")) { continue; }
          if (String(pfad).split("/").pop() === "00_sichern.ipynb") { continue; }
          zeile(String(pfad).split("/").pop(), alsText(wert));
          gefunden += 1;
        }
      }
      if (gefunden === 0) {
        meldung.textContent = "Keine geänderten Notebooks im Browser gefunden. Hast du dein Notebook gespeichert?";
      } else {
        meldung.textContent = gefunden + " Notebook(s) gefunden. Tippe bei dem, das du sichern willst, auf einen Knopf.";
      }
    } catch (e) {
      meldung.textContent = "Fehler beim Lesen des Browserspeichers: " + e;
    }
  })();
})();
</script>
"""

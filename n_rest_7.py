            response = requests.post(base + "/chat", json=payload, timeout=90)
            response.raise_for_status()
            data = response.json()
            answer = str(data.get("reply", "")).strip()
            if not answer:
                raise ValueError("Serwer zwrócił pustą odpowiedź.")
            report = {
                "models_used": data.get("models_used", []),
                "model_answers": data.get("model_answers", []),
                "synthesis_model": data.get("synthesis_model"),
                "errors": data.get("errors", []),
            }
            Clock.schedule_once(lambda _dt: self._show_reply(answer, report), 0)
        except requests.exceptions.ConnectionError:
            error = "Brak połączenia z serwerem. Sprawdź adres backendu i połączenie sieciowe."
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)
        except requests.exceptions.Timeout:
            error = "Serwer nie odpowiedział na czas. Spróbuj ponownie."
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)
        except (requests.RequestException, ValueError) as exc:
            error = f"Nie udało się uzyskać odpowiedzi: {exc}"
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)

    def _show_reply(self, answer, report=None):
        self.last_model_report = report or self.last_model_report
        self.history.append({"role": "assistant", "content": answer})
        self.persist()
        self.add_bubble(answer, "assistant")
        self.chat_screen.status_text = "Gotowy do rozmowy"
        self._unlock_send()
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.12)

    def _show_error(self, message):
        self.chat_screen.status_text = message
        self._unlock_send()

    def show_model_report(self):
        report = self.last_model_report
        models = report.get("models_used") or []
        lines = ["MODELE UŻYTE W OSTATNIEJ ODPOWIEDZI", ""]
        if models:
            lines.extend("• " + str(name) for name in models)
        else:
            lines.append("Brak danych. Wyślij pytanie, aby zobaczyć raport.")
        judge = report.get("synthesis_model")
        lines.extend(
            ["", "Model syntezy: " + (str(judge) if judge else "brak / synteza niedostępna")]
        )
        errors = report.get("errors") or []
        if errors:
            lines.extend(["", "Problemy modeli:"])
            lines.extend(
                "• {}: {}".format(item.get("model", "model"), item.get("error", "błąd"))
                for item in errors
            )
        for item in report.get("model_answers") or []:
            lines.extend(
                [
                    "",
                    "ODPOWIEDŹ: " + str(item.get("model", "model")),
                    str(item.get("answer", ""))[:1800],
                ]
            )
        content = Label(text="\n".join(lines), halign="left", valign="top")
        content.bind(size=lambda widget, size: setattr(widget, "text_size", (size[0] - 20, None)))
        from kivy.uix.scrollview import ScrollView

        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(content)
        Popup(title="NEXUS / MODELE", content=scroll, size_hint=(0.92, 0.82)).open()

    def open_memory_manager(self):
        from kivy.uix.button import Button
        from kivy.uix.scrollview import ScrollView


        content.add_widget(add)
        content.add_widget(close)
        refresh()
        popup.open()

    def confirm_clear_history(self):
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(Label(text="Usunąć całą lokalną historię rozmów?"))
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        popup = Popup(title="Potwierdź", content=content, size_hint=(0.85, 0.3))
        yes = __import__("kivy.uix.button", fromlist=["Button"]).Button(text="Usuń")
        no = __import__("kivy.uix.button", fromlist=["Button"]).Button(text="Anuluj")
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        yes.bind(on_release=lambda *_: self._clear_history(popup))
        no.bind(on_release=popup.dismiss)
        popup.open()

    def _clear_history(self, popup):
        self.history = []
        self.persist()
        self.render_history()
        popup.dismiss()
        self.chat_screen.status_text = "Historia wyczyszczona"

    def popup(self, title, message):
        Popup(title=title, content=Label(text=message), size_hint=(0.85, 0.3)).open()


if __name__ == "__main__":
    NexusApp().run()

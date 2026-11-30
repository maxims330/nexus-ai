        content = BoxLayout(orientation="vertical", padding=12, spacing=10)
        rows = BoxLayout(orientation="vertical", spacing=7, size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(rows)
        content.add_widget(scroll)

        popup = Popup(title="PAMIĘĆ NEXUSA", content=content, size_hint=(0.94, 0.82))

        def refresh():
            rows.clear_widgets()
            if not self.memory:
                rows.add_widget(
                    Label(
                        text="Pamięć jest pusta. Dodaj informację, którą NEXUS ma pamiętać.",
                        size_hint_y=None,
                        height=72,
                    )
                )
            for index, item in enumerate(list(self.memory)):
                line = BoxLayout(size_hint_y=None, height=64, spacing=5)
                label = Label(text=item, halign="left", valign="middle", size_hint_x=0.62)
                label.bind(size=lambda widget, size: setattr(widget, "text_size", (size[0], None)))
                edit = Button(text="EDYTUJ", size_hint_x=0.2)
                delete = Button(text="USUŃ", size_hint_x=0.18)
                edit.bind(on_release=lambda _btn, i=index: edit_memory(i))
                delete.bind(on_release=lambda _btn, i=index: delete_memory(i))
                line.add_widget(label)
                line.add_widget(edit)
                line.add_widget(delete)
                rows.add_widget(line)

        def edit_memory(index=None):
            from kivy.uix.textinput import TextInput

            is_new = index is None
            field = TextInput(
                text="" if is_new else self.memory[index],
                hint_text="Co NEXUS ma zapamiętać?",
                multiline=True,
                size_hint_y=1,
            )
            form = BoxLayout(orientation="vertical", padding=10, spacing=8)
            form.add_widget(field)
            actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
            save = Button(text="ZAPISZ")
            cancel = Button(text="ANULUJ")
            actions.add_widget(save)
            actions.add_widget(cancel)
            form.add_widget(actions)
            editor = Popup(
                title="NOWA INFORMACJA" if is_new else "EDYTUJ PAMIĘĆ",
                content=form,
                size_hint=(0.9, 0.55),
            )

            def save_item(*_):
                value = field.text.strip()[:500]
                if value:
                    if is_new:
                        if len(self.memory) >= 50:
                            self.popup("Limit pamięci", "Możesz zapisać maksymalnie 50 informacji.")
                            return
                        self.memory.append(value)
                    else:
                        self.memory[index] = value
                    self.persist()
                    refresh()
                editor.dismiss()

            save.bind(on_release=save_item)
            cancel.bind(on_release=editor.dismiss)
            editor.open()

        def delete_memory(index):
            del self.memory[index]
            self.persist()
            refresh()

        add = Button(text="DODAJ INFORMACJĘ", size_hint_y=None, height=46)
        close = Button(text="ZAMKNIJ", size_hint_y=None, height=42)
        add.bind(on_release=lambda *_: edit_memory())
        close.bind(on_release=popup.dismiss)

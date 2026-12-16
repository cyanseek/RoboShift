# OpenSkydive-Windows source notice

The adjacent [Voice.cs](Voice.cs) and [MeteredInput.cs](MeteredInput.cs) came from the local OpenSkydive-Windows 0.3.0.0 source tree. Both are unchanged. Copyright (c) 2026 cyanseek. Distributed under the included [MIT License](LICENSE).

- [Project](https://github.com/cyanseek/OpenSkydive-Windows)
- [src/Voice.cs](https://github.com/cyanseek/OpenSkydive-Windows/blob/main/src/Voice.cs)
- [src/MeteredInput.cs](https://github.com/cyanseek/OpenSkydive-Windows/blob/main/src/MeteredInput.cs)

The source snapshot is identified by SHA-256 over UTF-8 files with LF line endings. Links to the project may advance.

```text
1b6a41346bcf43eaae2ec65381466c2e6a938aa25966710e940f42ed5932940e  Voice.cs
5f730aaa2556bf98948a97ec18160db04917b6918fcf4d583babce853c7425f5  MeteredInput.cs
8749358c153b28bc8c46c563a9cce95069e319a756bf265a7991634e6740b17d  LICENSE
```

[Connector.cs](../Connector.cs) supplies RoboShift's host bindings and vocabulary. It invokes the upstream recognizer factory and metered stream on memory input. No OpenSkydive window, microphone entry point or desktop control path is used.

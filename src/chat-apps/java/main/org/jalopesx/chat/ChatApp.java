package org.jalopesx.chat;

import java.io.BufferedReader;
import java.io.Console;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/**
 * Interactive console chat with the model served by a local OpenAI-compatible server (vLLM).
 *
 * Usage: java -jar target/chat-apps/chat-apps.jar [--host localhost] [--port 8987] [--model ID] [--system TEXT] [--temperature 0.7]
 */
public class ChatApp {

    static final String HELP_TEXT = """
            Comandos disponíveis:
              /ajuda    mostra esta ajuda
              /limpar   começa uma conversa nova
              /modelo   mostra o modelo em uso
              /sair     termina a aplicação""";

    private final ChatClient _client;
    private final BufferedReader _in;
    private final PrintStream _out;

    public ChatApp(ChatClient client, BufferedReader in, PrintStream out) {
        _client = client;
        _in = in;
        _out = out;
    }

    /** Read-eval-print loop. Ends on /sair or end of input. */
    public void run() throws IOException {
        _out.println("Ligado ao modelo '" + _client.getModel() + "'. Escreve /ajuda para ver os comandos.");
        while (true) {
            _out.print("\nTu: ");
            _out.flush();
            String line = _in.readLine();
            if (line == null) {
                _out.println("\nAté logo!");
                return;
            }
            String message = line.strip();
            if (message.isEmpty()) {
                continue;
            }
            switch (message.toLowerCase(Locale.ROOT)) {
                case "/sair", "/exit", "/quit" -> {
                    _out.println("Até logo!");
                    return;
                }
                case "/ajuda" -> _out.println(HELP_TEXT);
                case "/limpar" -> {
                    _client.reset();
                    _out.println("Conversa reiniciada.");
                }
                case "/modelo" -> _out.println("Modelo: " + _client.getModel());
                default -> ask(message);
            }
        }
    }

    private void ask(String message) {
        _out.print("Modelo: ");
        try {
            _client.send(message, token -> {
                _out.print(token);
                _out.flush();
            });
            _out.println();
        } catch (ChatClientException e) {
            _out.println("\n[Erro ao comunicar com o modelo: " + e.getMessage() + "]");
        }
    }

    public static void main(String[] args) throws IOException {
        String host = "localhost";
        int port = 8987;
        String model = null;
        String systemPrompt = ChatClient.DEFAULT_SYSTEM_PROMPT;
        double temperature = ChatClient.DEFAULT_TEMPERATURE;
        try {
            for (int i = 0; i < args.length; i++) {
                switch (args[i]) {
                    case "--host" -> host = args[++i];
                    case "--port" -> port = Integer.parseInt(args[++i]);
                    case "--model" -> model = args[++i];
                    case "--system" -> systemPrompt = args[++i];
                    case "--temperature" -> temperature = Double.parseDouble(args[++i]);
                    default -> throw new IllegalArgumentException(args[i]);
                }
            }
        } catch (RuntimeException e) {
            System.err.println("Argumento inválido. Uso: [--host H] [--port P] [--model ID] [--system TEXTO] [--temperature T]");
            System.exit(2);
        }

        Charset charset = terminalCharset(System.console(), System.getProperty("stdout.encoding"));
        PrintStream out = new PrintStream(new FileOutputStream(FileDescriptor.out), true, charset);
        String baseUrl = "http://" + host + ":" + port + "/v1";
        ChatClient client;
        try {
            client = new ChatClient(baseUrl, model, systemPrompt, temperature);
        } catch (ChatClientException e) {
            System.err.println("Não foi possível ligar ao servidor em " + baseUrl + ": " + e.getMessage());
            System.exit(1);
            return;
        }
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, charset));
        new ChatApp(client, in, out).run();
    }

    /**
     * Charset used by the terminal (e.g. Cp850 on a Portuguese Windows console, UTF-8 after "chcp 65001"). Writing UTF-8 bytes to a Cp850 console shows "â" as "├ó".
     */
    static Charset terminalCharset(Console console, String stdoutEncoding) {
        if (console != null) {
            return console.charset();
        }
        try {
            if (stdoutEncoding != null && !stdoutEncoding.isBlank()) {
                return Charset.forName(stdoutEncoding);
            }
        } catch (IllegalArgumentException e) {
            // unknown or unsupported name: fall back to UTF-8
        }
        return StandardCharsets.UTF_8;
    }
}

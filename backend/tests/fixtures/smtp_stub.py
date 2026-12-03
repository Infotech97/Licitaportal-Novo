"""Local test sink. No relay, no authentication, no real recipients."""
import json
import socketserver


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b'220 localhost test SMTP\r\n')
        data = None
        while line := self.rfile.readline():
            if data is not None:
                if line == b'.\r\n':
                    self.server.messages.append(b''.join(data))
                    print(json.dumps({'accepted': len(self.server.messages), 'bytes': sum(map(len, data))}), flush=True)
                    data = None
                    self.wfile.write(b'250 accepted\r\n')
                else:
                    data.append(line)
            elif line.upper().startswith((b'EHLO', b'HELO')):
                self.wfile.write(b'250 localhost\r\n')
            elif line.upper().startswith(b'DATA'):
                data = []
                self.wfile.write(b'354 End with dot\r\n')
            elif line.upper().startswith(b'QUIT'):
                self.wfile.write(b'221 bye\r\n')
                return
            else:
                self.wfile.write(b'250 ok\r\n')


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address):
        self.messages = []
        super().__init__(address, Handler)


if __name__ == '__main__':
    with Server(('0.0.0.0', 1025)) as server:
        server.serve_forever()

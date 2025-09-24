#!/usr/bin/env python3
"""
Simple HTTP file upload server for receiving files from Windows
Usage: python3 upload_server.py [port] [upload_directory]
Default: port 8080, uploads to ./uploads/
"""

import cgi
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs


class FileUploadHandler(BaseHTTPRequestHandler):

    def __init__(self, *args, upload_dir="./uploads", **kwargs):
        self.upload_dir = upload_dir
        super().__init__(*args, **kwargs)

    def _secure_join(self, base_dir: str, filename: str) -> str:
        """Safely join a filename to base_dir ensuring it stays within base_dir.

        Prevents directory traversal by normalizing the path and verifying
        it remains inside the intended upload directory.
        """
        base_abs = os.path.abspath(base_dir)
        candidate_path = os.path.normpath(os.path.join(base_abs, filename))
        if not candidate_path.startswith(base_abs + os.sep):
            raise ValueError("Invalid filename path")
        return candidate_path

    def do_GET(self):
        """Handle GET requests - show simple status page"""
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()

        html = f"""
        <!DOCTYPE html>
        <html>
        <head><title>File Upload Server</title></head>
        <body>
            <h1>File Upload Server Running</h1>
            <p>Server is ready to receive files via HTTP POST</p>
            <p>Upload directory: {os.path.abspath(self.upload_dir)}</p>
            <p>Current time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            
            <h2>PowerShell Upload Example:</h2>
            <pre>
# Upload a single file
Invoke-WebRequest -Uri "http://your-linux-ip:8080/upload" -Method POST -InFile "C:\\path\\to\\file.txt"

# Upload with custom filename
$headers = @{{"filename" = "custom-name.txt"}}
Invoke-WebRequest -Uri "http://your-linux-ip:8080/upload" -Method POST -InFile "C:\\path\\to\\file.txt" -Headers $headers
            </pre>
        </body>
        </html>
        """
        self.wfile.write(html.encode())

    def do_POST(self):
        """Handle POST requests - receive uploaded files"""
        try:
            # Parse the request
            content_length = int(self.headers.get("Content-Length", 0))
            content_type = self.headers.get("Content-Type", "")

            if content_length == 0:
                self.send_error(400, "No content provided")
                return

            # Get filename from headers or generate one
            filename = self.headers.get("filename")
            if not filename:
                # Try to extract from Content-Disposition if present
                content_disposition = self.headers.get("Content-Disposition", "")
                if "filename=" in content_disposition:
                    filename = content_disposition.split("filename=")[1].strip('"')
                else:
                    # Generate timestamp-based filename
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"uploaded_file_{timestamp}.bin"

            # Sanitize filename
            filename = os.path.basename(filename)  # Remove any path components
            filename = "".join(
                c for c in filename if c.isalnum() or c in "._-"
            )  # Keep only safe chars
            if not filename:
                filename = f"file_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

            # Ensure upload directory exists
            os.makedirs(self.upload_dir, exist_ok=True)

            # Build a safe path for the uploaded file inside the upload directory
            try:
                counter = 1
                base_name, ext = os.path.splitext(filename)
                candidate_name = filename
                while True:
                    candidate_path = self._secure_join(self.upload_dir, candidate_name)
                    if not os.path.exists(candidate_path):
                        file_path = candidate_path
                        break
                    candidate_name = f"{base_name}_{counter}{ext}"
                    counter += 1
            except ValueError:
                self.send_error(400, "Invalid filename")
                return

            # Read and save the file
            with open(file_path, "wb") as f:
                remaining = content_length
                while remaining > 0:
                    chunk_size = min(8192, remaining)
                    chunk = self.rfile.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    remaining -= len(chunk)

            file_size = os.path.getsize(file_path)

            # Log the upload
            print(
                f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
                f"File uploaded: {filename} -> {file_path} ({file_size} bytes)"
            )

            # Send success response
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            response = {
                "status": "success",
                "message": "File uploaded successfully",
                "filename": filename,
                "path": file_path,
                "size": file_size,
            }

            self.wfile.write(json.dumps(response, indent=2).encode())

        except Exception as e:
            print(f"Error handling upload: {str(e)}")
            self.send_error(500, f"Upload failed: {str(e)}")

    def log_message(self, format, *args):
        """Override to customize logging"""
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {format % args}")


def create_handler_class(upload_dir):
    """Factory function to create handler with custom upload directory"""

    class CustomHandler(FileUploadHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, upload_dir=upload_dir, **kwargs)

    return CustomHandler


def main():
    # Parse command line arguments
    port = 8080
    upload_dir = "./uploads"

    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            print("Error: Port must be a number")
            sys.exit(1)

    if len(sys.argv) > 2:
        upload_dir = sys.argv[2]

    # Create upload directory if it doesn't exist
    os.makedirs(upload_dir, exist_ok=True)

    # Create server
    handler_class = create_handler_class(upload_dir)
    server = HTTPServer(("0.0.0.0", port), handler_class)

    print(f"File Upload Server Starting...")
    print(f"Port: {port}")
    print(f"Upload Directory: {os.path.abspath(upload_dir)}")
    print(f"Server URL: http://your-linux-ip:{port}/")
    print(f"Upload Endpoint: http://your-linux-ip:{port}/upload")
    print(
        f'Access from Windows using: Invoke-WebRequest -Uri "http://your-linux-ip:{port}/upload" -Method POST -InFile "path\\to\\file"'
    )
    print("Press Ctrl+C to stop the server")
    print("-" * 60)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.shutdown()


if __name__ == "__main__":
    main()

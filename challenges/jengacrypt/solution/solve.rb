# encoding: ASCII-8bit

require 'socket'
require 'timeout'
require_relative './libronsolve'

# Data files
SOLUTION_BIN = File.join(__dir__, '..', 'challenge', 'src', 'jengacrypt-solution')
CHALLENGE_BIN = File.join(__dir__, '..', 'distfiles', 'jengacrypt')
TARGET = File.join(__dir__, '..', 'distfiles', 'encrypted.bin')

not_flag = `#{ CHALLENGE_BIN } take-a-block-from-the-bottom-and-put-it-on-top decrypt 2>&1 < #{ TARGET }`
if not_flag.include?('CTF')
  raise 'The challenge binary has the solution!!'
end

flag = `#{ SOLUTION_BIN } take-a-block-from-the-bottom-and-put-it-on-top decrypt < #{ TARGET }`
check_flag(flag)
